import asyncio

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from companion.core.config import Settings

from .conftest import Clock


async def start(app: FastAPI, forwarded_for: str) -> int:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as visitor:
        response = await visitor.post(
            "/v1/session", json={}, headers={"x-forwarded-for": forwarded_for}
        )
        return response.status_code


async def test_limit_is_per_address_and_resets(
    app: FastAPI, settings: Settings, clock: Clock
) -> None:
    settings.sessions_per_hour_per_ip = 2
    assert [await start(app, "203.0.113.1") for _ in range(3)] == [200, 200, 429]
    assert await start(app, "203.0.113.2") == 200
    clock.advance(hours=1, seconds=1)
    assert await start(app, "203.0.113.1") == 200


async def test_forged_addresses_do_not_help(app: FastAPI, settings: Settings) -> None:
    settings.sessions_per_hour_per_ip = 1
    # The caller controls the left side; our proxy appends the real address on the right.
    assert await start(app, "1.1.1.1, 203.0.113.3") == 200
    assert await start(app, "2.2.2.2, 203.0.113.3") == 429


async def test_an_ipv6_network_counts_as_one(app: FastAPI, settings: Settings) -> None:
    settings.sessions_per_hour_per_ip = 1
    assert await start(app, "2001:db8:1:1::1") == 200
    assert await start(app, "2001:db8:1:1::2") == 429


async def test_simultaneous_requests_cannot_slip_through(app: FastAPI, settings: Settings) -> None:
    settings.sessions_per_hour_per_ip = 3
    codes = await asyncio.gather(*(start(app, "203.0.113.4") for _ in range(10)))
    assert codes.count(200) == 3


@pytest.mark.parametrize("address", ["203.0.113.5"])
async def test_the_address_itself_is_never_stored(app: FastAPI, address: str) -> None:
    await start(app, address)
    async with app.state.session_factory() as db:
        dump = await db.scalar(text("SELECT string_agg(s::text, ' ') FROM session_starts s"))
    assert address not in dump
