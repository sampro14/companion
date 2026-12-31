from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from companion.core.config import Settings

from .conftest import Clock, planner, propose, say


async def test_health(client: AsyncClient) -> None:
    assert (await client.get("/health/live")).status_code == 200
    assert (await client.get("/health/ready")).status_code == 200


async def test_requires_a_session(app: FastAPI) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as anonymous:
        response = await anonymous.get("/v1/planner")
    assert response.status_code == 401
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "unauthenticated"


async def test_session_cookie_is_protected_and_reused(client: AsyncClient) -> None:
    again = await client.post("/v1/session", json={})
    assert "set-cookie" not in again.headers
    client.cookies.clear()
    fresh = await client.post("/v1/session", json={})
    cookie = fresh.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


async def test_rejects_an_unknown_timezone(client: AsyncClient) -> None:
    response = await client.post("/v1/session", json={"timezone": "../etc/passwd"})
    assert response.status_code == 422


async def test_expired_session_is_refused(client: AsyncClient, clock: Clock) -> None:
    clock.advance(days=8)
    assert (await client.get("/v1/planner")).status_code == 401


async def test_deleting_a_session_removes_all_its_data(app: FastAPI, client: AsyncClient) -> None:
    marker = f"secret {uuid4().hex}"
    action_id = await propose(client, f"Add a task: {marker}")
    await client.post(f"/v1/actions/{action_id}/approve")
    assert (await client.delete("/v1/session")).status_code == 204
    async with app.state.session_factory() as db:
        for query in (
            "SELECT count(*) FROM messages WHERE text LIKE :m",
            "SELECT count(*) FROM tasks WHERE title LIKE :m",
            "SELECT count(*) FROM actions WHERE payload::text LIKE :m",
        ):
            assert await db.scalar(text(query), {"m": f"%{marker[7:]}%"}) == 0


async def test_past_times_are_refused_with_a_reason(client: AsyncClient) -> None:
    message = await say(client, "Remind me to stretch today at 9 am")
    assert message["action"] is None
    assert message["reply"] == "That time has already passed."


async def test_messages_are_returned_oldest_first(client: AsyncClient, clock: Clock) -> None:
    await say(client, "Add a task: first")
    clock.advance(minutes=1)
    await say(client, "Add a task: second")
    texts = [m["text"] for m in (await client.get("/v1/messages")).json()]
    assert texts == ["Add a task: first", "Add a task: second"]


@pytest.mark.parametrize("field", ["messages_per_hour", "global_messages_per_day"])
async def test_message_limits(settings: Settings, client: AsyncClient, field: str) -> None:
    await say(client, "Add a task: one")
    setattr(settings, field, 1)
    response = await client.post(
        "/v1/messages", json={"client_id": str(uuid4()), "text": "Add a task: two"}
    )
    assert response.status_code == 429


async def test_pending_limit(settings: Settings, client: AsyncClient) -> None:
    settings.max_pending_actions = 1
    await say(client, "Add a task: one")
    message = await say(client, "Add a task: two")
    assert message["action"] is None
    assert (await planner(client))["tasks"] == []
