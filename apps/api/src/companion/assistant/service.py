import json
import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from companion.actions import service as actions
from companion.assistant.models import Message
from companion.assistant.proposer import Context, EventRef, FactRef, Proposer, TaskRef, Turn
from companion.assistant.transcriber import Transcriber
from companion.core.config import Settings
from companion.core.errors import PolicyViolation, RateLimited
from companion.identity.models import User
from companion.memory.service import list_facts
from companion.planner.models import CalendarEvent, Task

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 50
CONTEXT_EVENTS = 200
CONTEXT_TASKS = 50
# Enough to answer a follow-up question; older turns only mislead.
HISTORY_TURNS = 4
HISTORY_WINDOW = timedelta(minutes=30)


async def handle_message(
    db: AsyncSession,
    user: User,
    client_id: uuid.UUID,
    text: str,
    now: datetime,
    proposer: Proposer,
    settings: Settings,
) -> Message:
    """Answer one message and store any proposal as pending. Never executes anything."""
    if existing := await _find_by_client_id(db, user.id, client_id):
        return existing
    await _check_quota(db, user.id, now, settings)
    context = await _load_context(db, user, now)
    # Return the connection to the pool: a model call can take seconds.
    await db.commit()

    started = perf_counter()
    understanding = await proposer.understand(text, context)
    logger.info(
        "message_understood",
        extra={
            "fields": {
                "engine": proposer.name,
                "proposed": [proposal.kind for proposal in understanding.proposals],
                "duration_ms": round((perf_counter() - started) * 1000),
            }
        },
    )

    reply = understanding.reply
    proposed = []
    for position, proposal in enumerate(understanding.proposals):
        try:
            proposed.append(await actions.propose(db, user.id, proposal, now, settings, position))
        except PolicyViolation as violation:
            # The calendar changed since the snapshot, or too many proposals are waiting.
            reply = f"{reply} {violation.detail}" if proposed else violation.detail

    message = Message(
        user_id=user.id,
        client_id=client_id,
        text=text,
        reply=reply,
        engine=proposer.name,
        steps=[asdict(step) for step in understanding.steps],
        actions=proposed,
        created_at=now,
    )
    db.add(message)
    user_id = user.id
    try:
        await db.commit()
    except IntegrityError:
        # The same message arrived twice at once. Keep the first; ours rolls back whole.
        await db.rollback()
        if existing := await _find_by_client_id(db, user_id, client_id):
            return existing
        raise
    return message


async def handle_recording(
    db: AsyncSession,
    user: User,
    client_id: uuid.UUID,
    wav: bytes,
    now: datetime,
    transcriber: Transcriber,
    proposer: Proposer,
    settings: Settings,
) -> Message:
    """Write down a recording, then treat the words as a typed message. Audio is not stored."""
    if existing := await _find_by_client_id(db, user.id, client_id):
        return existing
    await _check_quota(db, user.id, now, settings)
    await db.commit()

    started = perf_counter()
    text = await transcriber.transcribe(wav)
    logger.info(
        "recording_transcribed",
        extra={
            "fields": {
                "heard_speech": bool(text),
                "duration_ms": round((perf_counter() - started) * 1000),
            }
        },
    )
    if text:
        return await handle_message(db, user, client_id, text, now, proposer, settings)

    # Saved so that silent recordings count towards the limits. The history leaves it out.
    message = Message(
        user_id=user.id,
        client_id=client_id,
        text="",
        reply="I didn't hear anything.",
        engine=proposer.name,
        steps=[],
        actions=[],
        created_at=now,
    )
    db.add(message)
    await db.commit()
    return message


async def list_messages(db: AsyncSession, user_id: uuid.UUID) -> list[Message]:
    """The latest messages, oldest first."""
    rows = await db.scalars(
        select(Message)
        .where(Message.user_id == user_id, Message.text != "")
        .order_by(Message.created_at.desc())
        .limit(HISTORY_LIMIT)
    )
    return list(rows)[::-1]


async def _find_by_client_id(
    db: AsyncSession, user_id: uuid.UUID, client_id: uuid.UUID
) -> Message | None:
    message: Message | None = await db.scalar(
        select(Message).where(Message.user_id == user_id, Message.client_id == client_id)
    )
    return message


async def _check_quota(
    db: AsyncSession, user_id: uuid.UUID, now: datetime, settings: Settings
) -> None:
    mine = await db.scalar(
        select(func.count())
        .select_from(Message)
        .where(Message.user_id == user_id, Message.created_at > now - timedelta(hours=1))
    )
    if (mine or 0) >= settings.messages_per_hour:
        raise RateLimited("You've reached the hourly message limit for this demo.")
    everyone = await db.scalar(
        select(func.count())
        .select_from(Message)
        .where(Message.created_at > now - timedelta(days=1))
    )
    if (everyone or 0) >= settings.global_messages_per_day:
        raise RateLimited("The demo has reached its daily limit. Please come back tomorrow.")


async def _load_context(db: AsyncSession, user: User, now: datetime) -> Context:
    """Everything the proposer may know, read once."""
    events = await db.scalars(
        select(CalendarEvent)
        .where(
            CalendarEvent.user_id == user.id,
            CalendarEvent.ends_at > now,
            CalendarEvent.deleted_at.is_(None),
        )
        .order_by(CalendarEvent.starts_at)
        .limit(CONTEXT_EVENTS)
    )
    tasks = await db.scalars(
        select(Task)
        .where(Task.user_id == user.id)
        .order_by(Task.due_on.asc().nulls_last(), Task.created_at)
        .limit(CONTEXT_TASKS)
    )
    recent = await db.scalars(
        select(Message)
        .where(
            Message.user_id == user.id,
            Message.text != "",
            Message.created_at > now - HISTORY_WINDOW,
        )
        .order_by(Message.created_at.desc())
        .limit(HISTORY_TURNS)
    )
    return Context(
        now=now,
        zone=ZoneInfo(user.timezone),
        events=tuple(
            EventRef(id=e.id, title=e.title, starts_at=e.starts_at, ends_at=e.ends_at)
            for e in events
        ),
        tasks=tuple(TaskRef(title=t.title, person=t.person, due_on=t.due_on) for t in tasks),
        history=tuple(Turn(text=m.text, reply=_as_history(m)) for m in list(recent)[::-1]),
        facts=tuple(
            FactRef(id=f.id, text=f.text, saved_at=f.created_at, edited_at=f.edited_at)
            for f in await list_facts(db, user.id)
        ),
    )


def _as_history(message: Message) -> str:
    """The reply, plus what became of each proposal."""
    outcomes = (
        f"[{action.kind}, now {action.status}: {json.dumps(action.payload)}]"
        for action in message.actions
    )
    return " ".join((message.reply, *outcomes))
