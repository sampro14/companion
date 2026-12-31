from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from companion.core.config import Settings
from companion.notifications.models import PushSubscription
from companion.notifications.reminders import send_due_reminders
from companion.notifications.sender import Delivery

from .conftest import Clock, planner, propose


class FakeSender:
    def __init__(self, outcome: Delivery = Delivery.SENT) -> None:
        self.outcome = outcome
        self.sent: list[tuple[str, str]] = []

    async def send(self, subscription: PushSubscription, message: dict[str, str]) -> Delivery:
        self.sent.append((subscription.endpoint, message["body"]))
        return self.outcome


@pytest.fixture
def settings(settings: Settings) -> Settings:
    settings.vapid_public_key = "public"
    settings.vapid_private_key = "private"  # type: ignore[assignment]
    return settings


def subscription(name: str) -> dict[str, Any]:
    return {
        "endpoint": f"https://fcm.googleapis.com/fcm/send/{name}",
        "keys": {"p256dh": "BPk_abc", "auth": "abc"},
    }


@pytest.fixture
async def device(client: AsyncClient, request: pytest.FixtureRequest) -> str:
    """A visitor with one device and a reminder due at 11:00."""
    body = subscription(request.node.name)
    assert (await client.post("/v1/push", json=body)).status_code == 204
    action_id = await propose(client, "Remind me to stretch today at 11 am")
    await client.post(f"/v1/actions/{action_id}/approve")
    return str(body["endpoint"])


async def tick(app: FastAPI, clock: Clock, sender: FakeSender, device: str) -> list[str]:
    before = len(sender.sent)
    await send_due_reminders(app.state.session_factory, sender, clock.now)
    return [body for endpoint, body in sender.sent[before:] if endpoint == device]


async def test_notifies_once_when_due(app: FastAPI, clock: Clock, device: str) -> None:
    sender = FakeSender()
    assert await tick(app, clock, sender, device) == []
    clock.advance(hours=1)
    assert await tick(app, clock, sender, device) == ["Stretch"]
    assert await tick(app, clock, sender, device) == []


async def test_retries_then_gives_up(app: FastAPI, clock: Clock, device: str) -> None:
    sender = FakeSender(Delivery.RETRY)
    clock.advance(hours=1)
    assert await tick(app, clock, sender, device) == ["Stretch"]
    assert await tick(app, clock, sender, device) == ["Stretch"]
    clock.advance(hours=1)
    assert await tick(app, clock, sender, device) == ["Stretch"]
    assert await tick(app, clock, sender, device) == []


async def test_unsubscribed_browser_is_forgotten(
    app: FastAPI, clock: Clock, client: AsyncClient, device: str
) -> None:
    clock.advance(hours=1)
    await tick(app, clock, FakeSender(Delivery.GONE), device)
    async with app.state.session_factory() as db:
        assert await db.get(PushSubscription, device) is None


async def test_a_due_reminder_shows_until_done(
    clock: Clock, client: AsyncClient, device: str
) -> None:
    [reminder] = (await planner(client))["reminders"]
    assert reminder["is_due"] is False
    clock.advance(hours=1)
    [reminder] = (await planner(client))["reminders"]
    assert reminder["is_due"] is True
    done = await client.post(f"/v1/planner/reminders/{reminder['id']}/done")
    assert done.status_code == 204
    assert (await planner(client))["reminders"] == []


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/x",
        "https://localhost/x",
        "https://169.254.169.254/latest/meta-data",
        "https://fcm.googleapis.com.evil.example/x",
        "https://evil.example#.push.apple.com",
        "https://user@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8080/x",
    ],
)
async def test_only_real_push_services_are_accepted(client: AsyncClient, endpoint: str) -> None:
    body = {**subscription("x"), "endpoint": endpoint}
    assert (await client.post("/v1/push", json=body)).status_code == 422


async def test_device_limit(client: AsyncClient) -> None:
    codes = [
        (await client.post("/v1/push", json=subscription(f"limit-{i}"))).status_code
        for i in range(6)
    ]
    assert codes == [204] * 5 + [409]
