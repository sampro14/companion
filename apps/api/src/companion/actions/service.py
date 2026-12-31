"""The approval gate: the only code that changes an action's status.

pending -> executed -> undone
        -> failed
        -> rejected
        -> expired
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from companion.actions import handlers
from companion.actions.models import Action, ActionLogEntry, ActionStatus
from companion.actions.payloads import Proposal, payload_adapter
from companion.core.config import Settings
from companion.core.errors import Conflict, DomainError, NotFound, PolicyViolation

logger = logging.getLogger(__name__)


async def propose(
    db: AsyncSession,
    user_id: uuid.UUID,
    proposal: Proposal,
    now: datetime,
    settings: Settings,
    position: int = 0,
) -> Action:
    """Store a proposal as pending. The caller commits."""
    pending = await db.scalar(
        select(func.count())
        .select_from(Action)
        .where(
            Action.user_id == user_id,
            Action.status == ActionStatus.PENDING,
            Action.expires_at > now,
        )
    )
    if (pending or 0) >= settings.max_pending_actions:
        raise PolicyViolation(
            "Too many proposals are waiting. Approve or dismiss some of them first."
        )
    payload = await handlers.prepare(db, user_id, proposal, now)
    action = Action(
        id=uuid.uuid4(),
        user_id=user_id,
        kind=payload.kind,
        position=position,
        payload=payload.model_dump(mode="json"),
        created_at=now,
        expires_at=now + timedelta(hours=settings.action_ttl_hours),
        log=[],
    )
    _set_status(action, ActionStatus.PENDING, now)
    db.add(action)
    await db.flush()
    return action


async def approve(
    db: AsyncSession, user_id: uuid.UUID, action_id: uuid.UUID, now: datetime
) -> Action:
    """Execute a pending action. Approving it again returns the first outcome."""
    action = await _lock(db, user_id, action_id)
    if action.status == ActionStatus.EXECUTED:
        return action
    await _require_pending(db, action, now)

    try:
        async with db.begin_nested():
            result = await handlers.execute(
                db,
                user_id,
                payload_adapter.validate_python(action.payload),
                now,
                message_id=action.message_id,
            )
    except DomainError as error:
        action.failure_reason = error.detail
        _set_status(action, ActionStatus.FAILED, now)
    else:
        action.result = result
        action.approved_at = now
        action.executed_at = now
        _set_status(action, ActionStatus.EXECUTED, now)
    await db.commit()
    return action


async def reject(
    db: AsyncSession, user_id: uuid.UUID, action_id: uuid.UUID, now: datetime
) -> Action:
    action = await _lock(db, user_id, action_id)
    if action.status == ActionStatus.REJECTED:
        return action
    await _require_pending(db, action, now)
    _set_status(action, ActionStatus.REJECTED, now)
    await db.commit()
    return action


async def undo(db: AsyncSession, user_id: uuid.UUID, action_id: uuid.UUID, now: datetime) -> Action:
    action = await _lock(db, user_id, action_id)
    if action.status == ActionStatus.UNDONE:
        return action
    if action.status != ActionStatus.EXECUTED or action.result is None:
        raise Conflict("Only a completed action can be undone.")
    await handlers.undo(
        db, user_id, payload_adapter.validate_python(action.payload), action.result, now
    )
    _set_status(action, ActionStatus.UNDONE, now)
    await db.commit()
    return action


async def _lock(db: AsyncSession, user_id: uuid.UUID, action_id: uuid.UUID) -> Action:
    """Load an action and hold its row, so concurrent requests are handled one at a time."""
    action = await db.scalar(
        select(Action)
        .where(Action.id == action_id, Action.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if action is None:
        raise NotFound("No such action.")
    return action


async def _require_pending(db: AsyncSession, action: Action, now: datetime) -> None:
    if action.status == ActionStatus.PENDING and action.expires_at <= now:
        _set_status(action, ActionStatus.EXPIRED, now)
        await db.commit()
    if action.status != ActionStatus.PENDING:
        raise Conflict(f"This proposal is already {action.status}.")


def _set_status(action: Action, status: ActionStatus, now: datetime) -> None:
    action.status = status.value
    action.log.append(ActionLogEntry(status=status.value, at=now))
    logger.info(
        "action_status_changed",
        extra={"fields": {"action_id": action.id, "kind": action.kind, "status": status.value}},
    )
