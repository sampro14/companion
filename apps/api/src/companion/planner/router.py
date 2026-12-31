import uuid
from datetime import date, datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update

from companion.core.clock import Now
from companion.core.db import Db
from companion.core.errors import NotFound
from companion.identity.service import CurrentUser
from companion.planner.models import CalendarEvent, Draft, Reminder, SyncState, Task

router = APIRouter(prefix="/v1/planner", tags=["planner"])

LIMIT = 100


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID


class TaskOut(_Out):
    title: str
    person: str | None
    due_on: date | None


class EventOut(_Out):
    title: str
    starts_at: datetime
    ends_at: datetime
    sync_state: SyncState


class ReminderOut(_Out):
    title: str
    remind_at: datetime
    is_due: bool


class DraftOut(_Out):
    recipient: str
    body: str


class PlannerOut(BaseModel):
    tasks: list[TaskOut]
    events: list[EventOut]
    reminders: list[ReminderOut]
    drafts: list[DraftOut]


@router.get("")
async def get_planner(db: Db, user: CurrentUser, now: Now) -> PlannerOut:
    tasks = await db.scalars(
        select(Task)
        .where(Task.user_id == user.id)
        .order_by(Task.due_on.asc().nulls_last(), Task.created_at)
        .limit(LIMIT)
    )
    events = await db.scalars(
        select(CalendarEvent)
        .where(CalendarEvent.user_id == user.id, CalendarEvent.deleted_at.is_(None))
        .order_by(CalendarEvent.starts_at)
        .limit(LIMIT)
    )
    reminders = await db.scalars(
        select(Reminder)
        .where(Reminder.user_id == user.id, Reminder.done_at.is_(None))
        .order_by(Reminder.remind_at)
        .limit(LIMIT)
    )
    drafts = await db.scalars(
        select(Draft).where(Draft.user_id == user.id).order_by(Draft.created_at.desc()).limit(LIMIT)
    )
    return PlannerOut(
        tasks=[TaskOut.model_validate(row) for row in tasks],
        events=[EventOut.model_validate(row) for row in events],
        reminders=[
            ReminderOut(id=r.id, title=r.title, remind_at=r.remind_at, is_due=r.remind_at <= now)
            for r in reminders
        ],
        drafts=[DraftOut.model_validate(row) for row in drafts],
    )


@router.post("/reminders/{reminder_id}/done", status_code=204)
async def finish_reminder(reminder_id: uuid.UUID, db: Db, user: CurrentUser, now: Now) -> None:
    found = await db.scalar(
        update(Reminder)
        .where(Reminder.id == reminder_id, Reminder.user_id == user.id)
        .values(done_at=now)
        .returning(Reminder.id)
    )
    if found is None:
        raise NotFound("No such reminder.")
    await db.commit()
