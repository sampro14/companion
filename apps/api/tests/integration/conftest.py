from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from testcontainers.community.postgres import PostgresContainer

from companion.core.clock import utc_now
from companion.core.config import Settings
from companion.main import create_app

API_ROOT = Path(__file__).parents[2]


class Clock:
    # Wednesday 30 December 2026, 10:00 in India.
    now = datetime(2026, 12, 30, 4, 30, tzinfo=UTC)

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("pgvector/pgvector:pg17", driver="psycopg") as postgres:
        url = postgres.get_connection_url()
        config = Config(API_ROOT / "alembic.ini")
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        # Fails if the models and the migrations have drifted apart.
        command.check(config)
        yield url


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        database_url=database_url,
        proposer="rules",
        # Every test client shares one address.
        sessions_per_hour_per_ip=10_000,
    )


@pytest.fixture
async def app(settings: Settings, clock: Clock) -> AsyncIterator[FastAPI]:
    app = create_app(settings)
    app.dependency_overrides[utc_now] = lambda: clock.now
    async with app.router.lifespan_context(app):
        yield app


NewClient = Callable[[], Awaitable[AsyncClient]]


@pytest.fixture
async def new_client(app: FastAPI) -> AsyncIterator[NewClient]:
    """Create clients that each have their own visitor session."""
    async with AsyncExitStack() as stack:

        async def create() -> AsyncClient:
            client = await stack.enter_async_context(
                AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
            )
            response = await client.post("/v1/session", json={"timezone": "Asia/Kolkata"})
            assert response.status_code == 200
            return client

        yield create


@pytest.fixture
async def client(new_client: NewClient) -> AsyncClient:
    return await new_client()


async def say(client: AsyncClient, text: str) -> dict[str, Any]:
    response = await client.post("/v1/messages", json={"client_id": str(uuid4()), "text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def propose(client: AsyncClient, text: str) -> str:
    action = (await say(client, text))["action"]
    assert action is not None
    action_id: str = action["id"]
    return action_id


async def planner(client: AsyncClient) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get("/v1/planner")).json()
    return body
