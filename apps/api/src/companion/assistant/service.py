import logging
import uuid
from datetime import datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from companion.actions import service as actions
from companion.assistant.models import Message
from companion.assistant.proposer import Context, EventRef, Proposer
from companion.assistant.transcriber import Transcriber
from companion.core.config import Settings
from companion.core.errors import PolicyViolation, RateLimited
from companion.identity.models import User
from companion.planner.models import CalendarEvent

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 50
CONTEXT_EVENTS = 25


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
    context = Context(
        now=now, zone=ZoneInfo(user.timezone), events=await _upcoming_events(db, user.id, now)
    )
    # Return the connection to the pool: a model call can take seconds.
    await db.commit()

    started = perf_counter()
    understanding = await proposer.understand(text, context)
    logger.info(
        "message_understood",
        extra={
            "fields": {
                "engine": proposer.name,
                "proposed": understanding.proposal.kind if understanding.proposal else None,
                "duration_ms": round((perf_counter() - started) * 1000),
            }
        },
    )

    reply, action = understanding.reply, None
    if understanding.proposal is not None:
        try:
            action = await actions.propose(db, user.id, understanding.proposal, now, settings)
        except PolicyViolation as violation:
            reply = violation.detail

    message = Message(
        user_id=user.id,
        client_id=client_id,
        text=text,
        reply=reply,
        engine=proposer.name,
        action=action,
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
        action=None,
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


async def _upcoming_events(
    db: AsyncSession, user_id: uuid.UUID, now: datetime
) -> tuple[EventRef, ...]:
    rows = await db.scalars(
        select(CalendarEvent)
        .where(
            CalendarEvent.user_id == user_id,
            CalendarEvent.starts_at > now,
            CalendarEvent.deleted_at.is_(None),
        )
        .order_by(CalendarEvent.starts_at)
        .limit(CONTEXT_EVENTS)
    )
    return tuple(EventRef(id=e.id, title=e.title, starts_at=e.starts_at) for e in rows)
