import asyncio
import json
from enum import Enum, auto
from typing import Protocol

import requests
from pywebpush import WebPushException, webpush

from companion.core.config import Settings
from companion.notifications.models import PushSubscription


class Delivery(Enum):
    SENT = auto()
    GONE = auto()  # The browser unsubscribed.
    RETRY = auto()


class PushSender(Protocol):
    async def send(self, subscription: PushSubscription, message: dict[str, str]) -> Delivery: ...


class WebPushSender:
    """Encrypts each message for one browser and hands it to that browser's push service."""

    def __init__(self, settings: Settings) -> None:
        if settings.vapid_private_key is None:
            raise ValueError("push keys are not configured")
        self._private_key = settings.vapid_private_key.get_secret_value()
        self._subject = settings.vapid_subject

    async def send(self, subscription: PushSubscription, message: dict[str, str]) -> Delivery:
        info: dict[str, object] = {
            "endpoint": subscription.endpoint,
            "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
        }
        return await asyncio.to_thread(self._send, info, json.dumps(message))

    def _send(self, info: dict[str, object], data: str) -> Delivery:
        try:
            webpush(
                subscription_info=info,
                data=data,
                vapid_private_key=self._private_key,
                vapid_claims={"sub": self._subject},
                # A reminder that arrives an hour late is no longer useful.
                ttl=3600,
                timeout=10,
                headers={"Urgency": "high"},
            )
        except WebPushException as error:
            status = error.status_code or 0
            return Delivery.RETRY if status == 429 or status >= 500 else Delivery.GONE
        except requests.RequestException:
            return Delivery.RETRY
        except ValueError:
            # The browser's keys are malformed, so nothing can ever be sent to it.
            return Delivery.GONE
        return Delivery.SENT
