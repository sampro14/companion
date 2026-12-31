"""The things actions create: tasks, calendar events, reminders and message drafts."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from companion.core.db import Base


class OwnedRecord:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Task(OwnedRecord, Base):
    __tablename__ = "tasks"

    title: Mapped[str] = mapped_column(String(200))
    person: Mapped[str | None] = mapped_column(String(100))
    due_on: Mapped[date | None] = mapped_column(Date)


class SyncState(StrEnum):
    LOCAL = "local"  # Lives only in this app.
    PENDING = "pending"  # Approved here, not yet saved to Google.
    SYNCED = "synced"
    FAILED = "failed"  # Google refused it; the next sync restores Google's version.


class CalendarEvent(OwnedRecord, Base):
    """An event in the built-in calendar, or our copy of one in Google Calendar.

    For Google events this row is also the outbox: approval marks it pending in the same
    transaction, and the worker then pushes its current state.
    """

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint(
            "sync_state IN ('local','pending','synced','failed')", name="known_sync_state"
        ),
        CheckConstraint(
            "(google_event_id IS NULL) = (sync_state = 'local')", name="google_events_are_synced"
        ),
        UniqueConstraint("user_id", "google_event_id"),
        Index("ix_calendar_events_pending", "user_id", postgresql_where="sync_state = 'pending'"),
    )

    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_sample: Mapped[bool] = mapped_column(default=False, server_default="false")

    google_event_id: Mapped[str | None] = mapped_column(String(1024))
    # Google's version tag. None until Google has confirmed the event exists.
    google_etag: Mapped[str | None] = mapped_column(String(200))
    sync_state: Mapped[str] = mapped_column(
        String(16), default=SyncState.LOCAL, server_default="local"
    )
    # Goes up with every local change, so a push can tell if it sent an outdated version.
    revision: Mapped[int] = mapped_column(default=0, server_default="0")
    # Set when a Google event is deleted here but Google has not been told yet.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Reminder(OwnedRecord, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_due", "remind_at", postgresql_where="notified_at IS NULL"),
    )

    title: Mapped[str] = mapped_column(String(200))
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Draft(OwnedRecord, Base):
    __tablename__ = "drafts"

    recipient: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
