import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from companion.core.db import Base


class User(Base):
    """An anonymous demo visitor. Each one gets an isolated sandbox."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # SHA-256 of the session token: a database leak does not expose usable sessions.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    timezone: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SessionStart(Base):
    """Counts recent sessions per address. Kept apart from users so that deleting a session
    does not reset the count. Rows last an hour and hold a keyed hash, never the address."""

    __tablename__ = "session_starts"
    __table_args__ = (Index("ix_session_starts_ip_hash_created_at", "ip_hash", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ip_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
