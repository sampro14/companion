"""The things actions create: tasks, calendar events, reminders and message drafts."""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, func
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


class CalendarEvent(OwnedRecord, Base):
    __tablename__ = "calendar_events"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ends_after_start"),)

    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Reminder(OwnedRecord, Base):
    __tablename__ = "reminders"

    title: Mapped[str] = mapped_column(String(200))
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Draft(OwnedRecord, Base):
    __tablename__ = "drafts"

    recipient: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
