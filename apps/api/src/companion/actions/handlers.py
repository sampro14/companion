"""How each kind of action is checked, executed and undone.

`prepare` runs when an action is proposed. `execute` runs after approval, inside the same
database transaction as the status change, so an action takes effect exactly once or not at all.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, assert_never

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from companion.actions.payloads import (
    AddTask,
    CreateEvent,
    DraftMessage,
    MoveEvent,
    Payload,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    ProposeRemember,
    Remember,
    SetReminder,
)
from companion.actions.policy import check_move, check_time
from companion.core.errors import Conflict, PolicyViolation
from companion.google.service import is_connected
from companion.memory import service as memory
from companion.planner.models import (
    CalendarEvent,
    Draft,
    OwnedRecord,
    Reminder,
    SyncState,
    Task,
)


async def prepare(
    db: AsyncSession, user_id: uuid.UUID, proposal: Proposal, now: datetime
) -> Payload:
    """Apply policy to an untrusted proposal and return the payload to store."""
    if isinstance(proposal, ProposeMoveEvent):
        event = await _find_event(db, user_id, proposal.event_id)
        if event is None:
            raise PolicyViolation("I couldn't find that event on your calendar.")
        check_move(event.title, event.starts_at, proposal.new_starts_at)
        length = event.ends_at - event.starts_at
        payload: Payload = MoveEvent(
            event_id=event.id,
            new_starts_at=proposal.new_starts_at,
            allow_clash=proposal.allow_clash,
            event_title=event.title,
            current_starts_at=event.starts_at,
            calendar="google" if event.google_event_id else "companion",
            clashes_with=await _clashes(
                db, user_id, proposal.new_starts_at, length, ignore=event.id
            ),
        )
    elif isinstance(proposal, ProposeCreateEvent):
        payload = CreateEvent(
            **proposal.model_dump(),
            calendar="google" if await is_connected(db, user_id) else "companion",
            clashes_with=await _clashes(
                db,
                user_id,
                proposal.starts_at,
                timedelta(minutes=proposal.duration_minutes),
            ),
        )
    elif isinstance(proposal, ProposeRemember):
        old = await memory.find_fact(db, user_id, proposal.replaces) if proposal.replaces else None
        if proposal.replaces and old is None:
            raise PolicyViolation("I couldn't find the saved fact to correct.")
        payload = Remember(**proposal.model_dump(), replaces_text=old.text if old else None)
    else:
        payload = proposal
    _check_time(payload, now)
    return payload


async def execute(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: Payload,
    now: datetime,
    message_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Run an approved action. `message_id` is the message that asked for it."""
    # Time has passed since the proposal, so check again.
    _check_time(payload, now)
    match payload:
        case AddTask():
            return await _create(
                db,
                Task(
                    user_id=user_id,
                    title=payload.title,
                    person=payload.person,
                    due_on=payload.due_on,
                ),
            )
        case CreateEvent():
            event = CalendarEvent(
                id=uuid.uuid4(),
                user_id=user_id,
                title=payload.title,
                starts_at=payload.starts_at,
                ends_at=payload.starts_at + timedelta(minutes=payload.duration_minutes),
            )
            if payload.calendar == "google":
                if not await is_connected(db, user_id):
                    raise Conflict("Google Calendar is no longer connected.")
                # We choose Google's id, so sending the event twice cannot create two.
                event.google_event_id = event.id.hex
                event.sync_state = SyncState.PENDING
            return await _create(db, event)
        case SetReminder():
            return await _create(
                db, Reminder(user_id=user_id, title=payload.title, remind_at=payload.remind_at)
            )
        case DraftMessage():
            return await _create(
                db, Draft(user_id=user_id, recipient=payload.recipient, body=payload.body)
            )
        case MoveEvent():
            await _move(
                db,
                user_id,
                payload.event_id,
                expected=payload.current_starts_at,
                target=payload.new_starts_at,
            )
            return {"record_id": str(payload.event_id)}
        case Remember():
            return await memory.remember(
                db,
                user_id,
                payload.text,
                now,
                message_id=message_id,
                replaces=payload.replaces,
                replaces_text=payload.replaces_text,
            )
        case _:
            assert_never(payload)


async def undo(
    db: AsyncSession, user_id: uuid.UUID, payload: Payload, result: dict[str, Any], now: datetime
) -> None:
    record_id = uuid.UUID(result["record_id"])
    match payload:
        case AddTask():
            await _delete(db, Task, user_id, record_id)
        case CreateEvent():
            await _delete_event(db, user_id, record_id, now)
        case SetReminder():
            await _delete(db, Reminder, user_id, record_id)
        case DraftMessage():
            await _delete(db, Draft, user_id, record_id)
        case MoveEvent():
            await _move(
                db,
                user_id,
                record_id,
                expected=payload.new_starts_at,
                target=payload.current_starts_at,
            )
        case Remember():
            await memory.undo_remember(db, user_id, record_id)
        case _:
            assert_never(payload)


def _check_time(payload: Payload, now: datetime) -> None:
    match payload:
        case CreateEvent(starts_at=when) | SetReminder(remind_at=when):
            pass
        case MoveEvent(new_starts_at=when):
            pass
        case _:
            return
    check_time(when, now)


async def _create(
    db: AsyncSession, record: Task | CalendarEvent | Reminder | Draft
) -> dict[str, Any]:
    db.add(record)
    await db.flush()
    return {"record_id": str(record.id)}


async def _delete[T: OwnedRecord](
    db: AsyncSession, model: type[T], user_id: uuid.UUID, record_id: uuid.UUID
) -> None:
    deleted = await db.scalar(
        delete(model).where(model.id == record_id, model.user_id == user_id).returning(model.id)
    )
    if deleted is None:
        raise Conflict("There is nothing left to undo.")


async def _clashes(
    db: AsyncSession,
    user_id: uuid.UUID,
    starts_at: datetime,
    length: timedelta,
    ignore: uuid.UUID | None = None,
) -> tuple[str, ...]:
    """Titles of overlapping events, to show on the card."""
    query = (
        select(CalendarEvent.title)
        .where(
            CalendarEvent.user_id == user_id,
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.starts_at < starts_at + length,
            CalendarEvent.ends_at > starts_at,
        )
        .order_by(CalendarEvent.starts_at)
        .limit(3)
    )
    if ignore is not None:
        query = query.where(CalendarEvent.id != ignore)
    return tuple(await db.scalars(query))


async def _delete_event(
    db: AsyncSession, user_id: uuid.UUID, event_id: uuid.UUID, now: datetime
) -> None:
    event = await _find_event(db, user_id, event_id, lock=True)
    if event is None:
        raise Conflict("There is nothing left to undo.")
    if event.google_event_id is None:
        await db.delete(event)
    else:
        event.deleted_at = now
        _mark_changed(event)
    await db.flush()


def _mark_changed(event: CalendarEvent) -> None:
    event.revision += 1
    if event.google_event_id is not None:
        event.sync_state = SyncState.PENDING


async def _find_event(
    db: AsyncSession, user_id: uuid.UUID, event_id: uuid.UUID, *, lock: bool = False
) -> CalendarEvent | None:
    query = select(CalendarEvent).where(
        CalendarEvent.id == event_id,
        CalendarEvent.user_id == user_id,
        CalendarEvent.deleted_at.is_(None),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    event: CalendarEvent | None = await db.scalar(query)
    return event


async def _move(
    db: AsyncSession,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    *,
    expected: datetime,
    target: datetime,
) -> None:
    """Move an event only if it is still where the user last saw it."""
    event = await _find_event(db, user_id, event_id, lock=True)
    if event is None:
        raise Conflict("That event is no longer on your calendar.")
    if event.starts_at != expected:
        raise Conflict("That event has changed since. Ask me again to use its new time.")
    duration = event.ends_at - event.starts_at
    event.starts_at = target
    event.ends_at = target + duration
    _mark_changed(event)
    await db.flush()
