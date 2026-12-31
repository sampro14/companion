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
    ProposeMoveEvent,
    SetReminder,
)
from companion.core.errors import Conflict, PolicyViolation
from companion.planner.models import CalendarEvent, Draft, OwnedRecord, Reminder, Task

MAX_AHEAD = timedelta(days=366)


async def prepare(
    db: AsyncSession, user_id: uuid.UUID, proposal: Proposal, now: datetime
) -> Payload:
    """Apply policy to an untrusted proposal and return the payload to store."""
    if isinstance(proposal, ProposeMoveEvent):
        event = await _find_event(db, user_id, proposal.event_id)
        if event is None:
            raise PolicyViolation("I couldn't find that event on your calendar.")
        payload: Payload = MoveEvent(
            event_id=event.id,
            new_starts_at=proposal.new_starts_at,
            event_title=event.title,
            current_starts_at=event.starts_at,
        )
    else:
        payload = proposal
    _check_time(payload, now)
    return payload


async def execute(
    db: AsyncSession, user_id: uuid.UUID, payload: Payload, now: datetime
) -> dict[str, Any]:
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
            return await _create(
                db,
                CalendarEvent(
                    user_id=user_id,
                    title=payload.title,
                    starts_at=payload.starts_at,
                    ends_at=payload.starts_at + timedelta(minutes=payload.duration_minutes),
                ),
            )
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
        case _:
            assert_never(payload)


async def undo(
    db: AsyncSession, user_id: uuid.UUID, payload: Payload, result: dict[str, Any]
) -> None:
    record_id = uuid.UUID(result["record_id"])
    match payload:
        case AddTask():
            await _delete(db, Task, user_id, record_id)
        case CreateEvent():
            await _delete(db, CalendarEvent, user_id, record_id)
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
    if when <= now:
        raise PolicyViolation("That time has already passed.")
    if when > now + MAX_AHEAD:
        raise PolicyViolation("That is more than a year away.")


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


async def _find_event(
    db: AsyncSession, user_id: uuid.UUID, event_id: uuid.UUID, *, lock: bool = False
) -> CalendarEvent | None:
    query = select(CalendarEvent).where(
        CalendarEvent.id == event_id, CalendarEvent.user_id == user_id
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
    await db.flush()
