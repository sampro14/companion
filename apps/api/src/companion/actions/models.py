import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from companion.core.db import Base


class ActionStatus(StrEnum):
    PENDING = "pending"
    EXECUTED = "executed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    FAILED = "failed"
    UNDONE = "undone"


class Action(Base):
    """A proposal and everything that happened to it.

    The check constraints and the trigger in the first migration back up the service layer:
    even buggy code cannot store an executed action without an approval, or change a payload
    after the user has seen it.
    """

    __tablename__ = "actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','executed','rejected','expired','failed','undone')",
            name="known_status",
        ),
        CheckConstraint(
            "status NOT IN ('executed','undone') "
            "OR (approved_at IS NOT NULL AND executed_at IS NOT NULL)",
            name="execution_requires_approval",
        ),
        Index("ix_actions_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), index=True
    )
    # Order within the message that proposed it.
    position: Mapped[int] = mapped_column(default=0, server_default="0")
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default=ActionStatus.PENDING)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    log: Mapped[list["ActionLogEntry"]] = relationship(
        order_by="ActionLogEntry.id", lazy="selectin", passive_deletes=True
    )


class ActionLogEntry(Base):
    """Append-only audit trail: one row per state change."""

    __tablename__ = "action_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    action_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("actions.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
