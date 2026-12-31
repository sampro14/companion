import asyncio

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text

from companion import worker
from companion.core.config import Settings


async def test_runs_jobs_alone_and_stops_cleanly(
    app: FastAPI, client: AsyncClient, settings: Settings
) -> None:
    async with app.state.session_factory() as db:
        await db.execute(text("UPDATE users SET expires_at = now() - interval '1 day'"))
        await db.commit()
    settings.worker_interval_seconds = 0.05
    stop = asyncio.Event()
    # Two at once: the second must neither crash nor block the first.
    workers = [asyncio.create_task(worker.run(settings, stop)) for _ in range(2)]
    async with asyncio.timeout(10), app.state.session_factory() as db:
        while await db.scalar(text("SELECT count(*) FROM users")):
            await db.commit()
            await asyncio.sleep(0.05)
        stop.set()
        await asyncio.gather(*workers)
