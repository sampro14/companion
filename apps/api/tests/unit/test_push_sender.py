"""Sends real encrypted messages to a local HTTP server and reads them as a browser would."""

import base64
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import http_ece
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from companion.core.config import Settings
from companion.notifications.models import PushSubscription
from companion.notifications.sender import Delivery, WebPushSender

ROOT = Path(__file__).parents[2]


def encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture
def push_service() -> Iterator[Any]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.received = (self.headers, body)  # type: ignore[attr-defined]
            self.send_response(server.answer)  # type: ignore[attr-defined]
            self.end_headers()

        def log_message(self, *_: object) -> None: ...

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def sender() -> WebPushSender:
    # Uses the real key script, so its output format is covered too.
    output = subprocess.run(  # noqa: S603
        [sys.executable, ROOT / "scripts/generate_push_keys.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    keys = dict(line.split("=", 1) for line in output.split())
    return WebPushSender(
        Settings(_env_file=None, vapid_private_key=keys["COMPANION_VAPID_PRIVATE_KEY"])  # type: ignore[call-arg, arg-type]
    )


def browser(port: int) -> tuple[ec.EllipticCurvePrivateKey, bytes, PushSubscription]:
    key, auth = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return (
        key,
        auth,
        PushSubscription(
            endpoint=f"http://127.0.0.1:{port}/device", p256dh=encode(public), auth=encode(auth)
        ),
    )


async def test_the_browser_can_read_the_message(push_service: Any, sender: WebPushSender) -> None:
    push_service.answer = 201
    key, auth, subscription = browser(push_service.server_port)
    message = {"title": "Reminder", "body": "बिजली का बिल", "tag": "1"}
    assert await sender.send(subscription, message) is Delivery.SENT
    headers, body = push_service.received
    assert headers["Authorization"].startswith("vapid ")
    assert json.loads(http_ece.decrypt(body, private_key=key, auth_secret=auth)) == message


@pytest.mark.parametrize(
    ("status", "expected"),
    [(410, Delivery.GONE), (404, Delivery.GONE), (429, Delivery.RETRY), (503, Delivery.RETRY)],
)
async def test_failures(
    push_service: Any, sender: WebPushSender, status: int, expected: Delivery
) -> None:
    push_service.answer = status
    _, _, subscription = browser(push_service.server_port)
    assert await sender.send(subscription, {"body": "x"}) is expected


async def test_unreachable_service_is_retried(sender: WebPushSender) -> None:
    _, _, subscription = browser(9)
    assert await sender.send(subscription, {"body": "x"}) is Delivery.RETRY


async def test_malformed_browser_keys_are_dropped(sender: WebPushSender) -> None:
    broken = PushSubscription(endpoint="http://127.0.0.1:9/x", p256dh="BPk_abc", auth="abc")
    assert await sender.send(broken, {"body": "x"}) is Delivery.GONE
