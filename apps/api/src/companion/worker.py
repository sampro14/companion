"""Background work: reminder notifications, Google Calendar sync and removing old sessions.

Run with `python -m companion.worker`. Extra copies are safe; they wait as standbys.
"""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable
from datetime import datetime

import httpx2
from sqlalchemy import delete, text

from companion.core.clock import utc_now
from companion.core.config import Settings, get_settings
from companion.core.db import create_engine, create_session_factory
from companion.core.logging import configure_logging
from companion.google.client import GoogleClient
from companion.google.service import GoogleConnector
from companion.google.sync import sync_google
from companion.identity.models import User
from companion.notifications.reminders import send_due_reminders
from companion.notifications.sender import WebPushSender

logger = logging.getLogger(__name__)

LOCK_ID = 727001


async def run(settings: Settings, stop: asyncio.Event) -> None:
    engine = create_engine(settings.database_url)
    sessions = create_session_factory(engine)
    jobs: dict[str, Callable[[datetime], Awaitable[None]]] = {}

    async def purge_expired_users(now: datetime) -> None:
        async with sessions() as db:
            await db.execute(delete(User).where(User.expires_at <= now))
            await db.commit()

    jobs["purge_expired_users"] = purge_expired_users
    if settings.push_enabled:
        sender = WebPushSender(settings)
        jobs["reminders"] = lambda now: send_due_reminders(sessions, sender, now)

    async with httpx2.AsyncClient(timeout=10) as http:
        if settings.google_enabled:
            connector = GoogleConnector(GoogleClient(settings, http), settings)
            jobs["google"] = lambda now: sync_google(sessions, connector, now)

        logger.info("worker_started", extra={"fields": {"jobs": list(jobs)}})
        while not stop.is_set():
            try:
                # Only one worker acts at a time. Postgres frees the lock if this one dies.
                async with engine.connect() as lock:
                    held = await lock.scalar(
                        text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_ID}
                    )
                    await lock.commit()
                    if held:
                        try:
                            await asyncio.gather(*(_run_job(n, j) for n, j in jobs.items()))
                        finally:
                            await lock.execute(
                                text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID}
                            )
                            await lock.commit()
            except Exception:
                logger.exception("worker_round_failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), settings.worker_interval_seconds)
    await engine.dispose()


async def _run_job(name: str, job: Callable[[datetime], Awaitable[None]]) -> None:
    """One failing job must not stop the others or end the worker."""
    try:
        await job(utc_now())
    except Exception:
        logger.exception("job_failed", extra={"fields": {"job": name}})


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await run(settings, stop)


if __name__ == "__main__":
    asyncio.run(main())
