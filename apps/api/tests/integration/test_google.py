from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text

from companion.core.config import Settings
from companion.google.client import GoogleClient
from companion.google.service import GoogleConnector
from companion.google.sync import sync_google

from .conftest import Clock, NewClient, planner, propose, say
from .fake_google import FakeGoogle

Sync = Callable[[], Awaitable[None]]


@pytest.fixture
def google() -> FakeGoogle:
    fake = FakeGoogle()
    # Friday 1 January, 11:00 to 11:45 in India.
    fake.put("dentist", "Dentist", "2027-01-01T11:00:00+05:30", "2027-01-01T11:45:00+05:30")
    return fake


@pytest.fixture
async def sync(app: FastAPI, google: FakeGoogle, clock: Clock) -> AsyncIterator[Sync]:
    settings = Settings(_env_file=None, google_client_id="id", google_client_secret="secret")  # type: ignore[call-arg, arg-type]
    async with httpx2.AsyncClient(transport=google.transport()) as http:
        app.state.google = GoogleConnector(GoogleClient(settings, http), settings)

        async def run() -> None:
            clock.advance(minutes=6)
            await sync_google(app.state.session_factory, app.state.google, clock.now)

        yield run
    # Later tests share the database; leave nothing for their syncs to pick up.
    async with app.state.session_factory() as db:
        await db.execute(text("DELETE FROM google_accounts"))
        await db.commit()


async def sign_in(client: AsyncClient, code: str = "good-code") -> Response:
    redirect = await client.post("/v1/google/connect")
    assert redirect.status_code == 303
    state = parse_qs(urlsplit(redirect.headers["location"]).query)["state"][0]
    # The cookie is scoped to the public path, which the web app maps to the API's path.
    client.cookies.set("companion_google_state", state)
    return await client.get("/v1/google/callback", params={"state": state, "code": code})


@pytest.fixture
async def connected(client: AsyncClient, sync: Sync) -> AsyncClient:
    assert (await sign_in(client)).headers["location"] == "/?google=connected"
    await sync()
    return client


async def events(client: AsyncClient) -> dict[str, dict[str, Any]]:
    return {e["title"]: e for e in (await planner(client))["events"]}


async def approve(client: AsyncClient, message: str) -> str:
    action_id = await propose(client, message)
    response = await client.post(f"/v1/actions/{action_id}/approve")
    assert response.json()["status"] == "executed"
    return action_id


async def test_connecting_replaces_the_sample_calendar(connected: AsyncClient) -> None:
    assert list(await events(connected)) == ["Dentist"]
    assert (await connected.get("/v1/google")).json()["status"] == "connected"


async def test_all_day_events_are_left_out(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    google.events["day"] = {
        "id": "day",
        "etag": '"x"',
        "summary": "Holiday",
        "start": {"date": "2027-01-02"},
        "end": {"date": "2027-01-03"},
    }
    await sync()
    assert "Holiday" not in await events(connected)


async def test_nothing_reaches_google_without_approval(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    message = await say(connected, "Move the dentist to Monday at 4")
    assert message["actions"][0]["payload"]["calendar"] == "google"
    rejected = await propose(connected, "Schedule a meeting with Neha on Monday at 4")
    await connected.post(f"/v1/actions/{rejected}/reject")
    await sync()
    assert google.writes == []


async def test_create_and_undo_reach_google(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    action_id = await approve(connected, "Schedule a meeting with Neha on Monday at 4")
    assert (await events(connected))["Meeting with Neha"]["sync_state"] == "pending"
    await sync()
    assert (await events(connected))["Meeting with Neha"]["sync_state"] == "synced"
    assert "Meeting with Neha" in [e["summary"] for e in google.events.values()]

    await connected.post(f"/v1/actions/{action_id}/undo")
    assert "Meeting with Neha" not in await events(connected)
    await sync()
    assert list(google.events) == ["dentist"]


async def test_move_and_undo_reach_google(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    action_id = await approve(connected, "Move the dentist to Monday at 4")
    await sync()
    assert google.events["dentist"]["start"]["dateTime"] == "2027-01-04T10:30:00+00:00"
    assert google.events["dentist"]["end"]["dateTime"] == "2027-01-04T11:15:00+00:00"
    await connected.post(f"/v1/actions/{action_id}/undo")
    await sync()
    assert google.events["dentist"]["start"]["dateTime"] == "2027-01-01T05:30:00+00:00"


async def test_a_newer_change_in_google_wins(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    await approve(connected, "Move the dentist to Monday at 4")
    google.put("dentist", "Dentist", "2027-01-02T09:00:00+05:30", "2027-01-02T09:45:00+05:30")
    await sync()
    assert google.events["dentist"]["start"]["dateTime"] == "2027-01-02T09:00:00+05:30"
    event = (await events(connected))["Dentist"]
    assert (event["sync_state"], event["starts_at"]) == ("failed", "2027-01-02T03:30:00Z")


async def test_undo_does_not_delete_an_event_changed_in_google(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    action_id = await approve(connected, "Schedule a meeting with Neha on Monday at 4")
    await sync()
    google_id = next(i for i in google.events if i != "dentist")
    google.put(google_id, "Now important", "2027-01-05T09:00:00Z", "2027-01-05T10:00:00Z")
    await connected.post(f"/v1/actions/{action_id}/undo")
    await sync()
    assert google_id in google.events
    assert (await events(connected))["Now important"]["sync_state"] == "failed"


async def test_a_lost_answer_does_not_create_a_second_event(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    await approve(connected, "Schedule a meeting with Neha on Monday at 4")
    google.lose_next_answer = True
    for _ in range(3):
        await sync()
    assert len(google.events) == 2
    assert (await events(connected))["Meeting with Neha"]["sync_state"] == "synced"


async def test_an_outage_only_delays_the_change(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    await approve(connected, "Move the dentist to Monday at 4")
    google.down = True
    await sync()
    assert (await events(connected))["Dentist"]["sync_state"] == "pending"
    google.down = False
    await sync()
    assert google.events["dentist"]["start"]["dateTime"] == "2027-01-04T10:30:00+00:00"


async def test_events_deleted_in_google_disappear(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    google.events.clear()
    await sync()
    assert await events(connected) == {}


async def test_far_away_events_are_kept(connected: AsyncClient, sync: Sync) -> None:
    await approve(connected, "Schedule a meeting with Neha on 5 June at 4")
    for _ in range(2):
        await sync()
    assert (await events(connected))["Meeting with Neha"]["sync_state"] == "synced"


async def test_revoked_access_asks_to_reconnect(
    connected: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    await approve(connected, "Move the dentist to Monday at 4")
    google.revoked = True
    await sync()
    assert (await connected.get("/v1/google")).json()["status"] == "needs_reconnect"
    google.revoked = False
    await sign_in(connected)
    await sync()
    assert google.events["dentist"]["start"]["dateTime"] == "2027-01-04T10:30:00+00:00"


async def test_disconnect_forgets_events_and_revokes(
    connected: AsyncClient, google: FakeGoogle
) -> None:
    action_id = await propose(connected, "Schedule a meeting with Neha on Monday at 4")
    assert (await connected.delete("/v1/google")).status_code == 204
    assert google.revoked
    assert await events(connected) == {}
    assert "dentist" in google.events
    body = (await connected.post(f"/v1/actions/{action_id}/approve")).json()
    assert body["failure_reason"] == "Google Calendar is no longer connected."


async def test_deleting_the_session_revokes_access(
    connected: AsyncClient, google: FakeGoogle
) -> None:
    assert (await connected.delete("/v1/session")).status_code == 204
    assert google.revoked


async def test_the_token_is_encrypted_at_rest(app: FastAPI, connected: AsyncClient) -> None:
    async with app.state.session_factory() as db:
        stored = await db.scalar(text("SELECT refresh_token_encrypted FROM google_accounts"))
    assert "refresh" not in stored


async def test_a_sign_in_link_from_someone_else_is_refused(
    client: AsyncClient, new_client: NewClient, sync: Sync
) -> None:
    attacker = await new_client()
    redirect = await attacker.post("/v1/google/connect")
    state = parse_qs(urlsplit(redirect.headers["location"]).query)["state"][0]
    response = await client.get("/v1/google/callback", params={"state": state, "code": "good-code"})
    assert response.headers["location"] == "/?google=failed"


async def test_a_sign_in_works_only_once(client: AsyncClient, sync: Sync) -> None:
    first = await sign_in(client)
    state = parse_qs(str(first.request.url).split("?")[1])["state"][0]
    client.cookies.set("companion_google_state", state)
    again = await client.get("/v1/google/callback", params={"state": state, "code": "good-code"})
    assert again.headers["location"] == "/?google=failed"


async def test_unticked_calendar_permission_is_not_a_connection(
    client: AsyncClient, google: FakeGoogle, sync: Sync
) -> None:
    google.scope = "openid"
    assert (await sign_in(client)).headers["location"] == "/?google=failed"
    assert (await client.get("/v1/google")).json()["status"] == "disconnected"


async def test_unavailable_without_credentials(client: AsyncClient) -> None:
    assert (await client.get("/v1/google")).json()["status"] == "unavailable"
    assert (await client.post("/v1/google/connect")).status_code == 404
