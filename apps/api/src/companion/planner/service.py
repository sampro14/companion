from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from companion.identity.models import User
from companion.planner.models import CalendarEvent

SAMPLE_EVENTS = (
    ("Design review", 1, time(15, 0), 60),
    ("Call with Ravi", 2, time(11, 0), 30),
    ("Sprint planning", 4, time(10, 0), 60),
)


def add_sample_events(db: AsyncSession, user: User, now: datetime) -> None:
    """Give a new visitor something to move around."""
    zone = ZoneInfo(user.timezone)
    today = now.astimezone(zone).date()
    for title, days_ahead, at, minutes in SAMPLE_EVENTS:
        starts_at = datetime.combine(today + timedelta(days=days_ahead), at, zone)
        db.add(
            CalendarEvent(
                user_id=user.id,
                title=title,
                starts_at=starts_at,
                ends_at=starts_at + timedelta(minutes=minutes),
                is_sample=True,
            )
        )
