import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from companion.notifications.models import PushSubscription
from companion.notifications.sender import Delivery, PushSender
from companion.planner.models import Reminder

logger = logging.getLogger(__name__)

BATCH = 50
# After this long, stop retrying. The reminder still shows as due in the app.
GIVE_UP_AFTER = timedelta(hours=1)


async def send_due_reminders(
    sessions: async_sessionmaker[AsyncSession], sender: PushSender, now: datetime
) -> None:
    """Notify every device about reminders that have come due.

    A crash after sending can repeat a notification. That is better than losing one, and the
    browser replaces an earlier notification that has the same tag.
    """
    async with sessions() as db:
        due = list(
            await db.scalars(
                select(Reminder)
                .where(
                    Reminder.remind_at <= now,
                    Reminder.notified_at.is_(None),
                    Reminder.done_at.is_(None),
                )
                .order_by(Reminder.remind_at)
                .limit(BATCH)
            )
        )
        for reminder in due:
            devices = list(
                await db.scalars(
                    select(PushSubscription).where(PushSubscription.user_id == reminder.user_id)
                )
            )
            message = {"title": "Reminder", "body": reminder.title, "tag": str(reminder.id)}
            retry = False
            for device in devices:
                outcome = await sender.send(device, message)
                if outcome is Delivery.GONE:
                    await db.delete(device)
                retry = retry or outcome is Delivery.RETRY
            if not retry or reminder.remind_at <= now - GIVE_UP_AFTER:
                reminder.notified_at = now
            await db.commit()
            logger.info(
                "reminder_processed",
                extra={"fields": {"devices": len(devices), "will_retry": retry}},
            )
