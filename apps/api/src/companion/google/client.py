"""The few Google endpoints this app uses, over plain HTTP."""

import base64
import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote, urlencode

import httpx2

from companion.core.config import Settings

SCOPE = "https://www.googleapis.com/auth/calendar.events"
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
MAX_PAGES = 5


class GoogleError(Exception):
    """A temporary problem. Trying again later may work."""


class AccessLost(GoogleError):
    """The user must connect again."""


class Refused(GoogleError):
    """Google will not accept this request, however often it is repeated."""

    def __init__(self, status: int) -> None:
        super().__init__(f"Google answered {status}")
        self.status = status


@dataclass(frozen=True)
class RemoteEvent:
    id: str
    etag: str
    title: str
    starts_at: datetime
    ends_at: datetime


class GoogleClient:
    def __init__(self, settings: Settings, http: httpx2.AsyncClient) -> None:
        self._settings = settings
        self._http = http

    @property
    def redirect_uri(self) -> str:
        return f"{self._settings.public_url.rstrip('/')}/api/v1/google/callback"

    def authorize_url(self, state: str, code_verifier: str) -> str:
        digest = hashlib.sha256(code_verifier.encode()).digest()
        query = {
            "client_id": self._settings.google_client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
            # Both are needed for Google to return a refresh token every time.
            "access_type": "offline",
            "prompt": "consent",
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    async def exchange_code(self, code: str, code_verifier: str) -> str:
        """Return a refresh token that covers the calendar."""
        body = await self._token(
            grant_type="authorization_code",
            code=code,
            code_verifier=code_verifier,
            redirect_uri=self.redirect_uri,
        )
        # Google lets people untick a permission and still continue.
        if SCOPE not in body.get("scope", "").split() or "refresh_token" not in body:
            raise AccessLost("calendar permission was not granted")
        token: str = body["refresh_token"]
        return token

    async def access_token(self, refresh_token: str) -> str:
        body = await self._token(grant_type="refresh_token", refresh_token=refresh_token)
        token: str = body["access_token"]
        return token

    async def revoke(self, refresh_token: str) -> None:
        await self._send("POST", REVOKE_URL, data={"token": refresh_token})

    async def list_events(
        self, access_token: str, start: datetime, end: datetime
    ) -> list[RemoteEvent]:
        """Timed events in the window. All-day and cancelled ones are left out."""
        params = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": "250",
        }
        found: list[RemoteEvent] = []
        for _ in range(MAX_PAGES):
            body = (await self._api("GET", "", access_token, params=params)).json()
            found += [e for item in body.get("items", []) if (e := _parse(item))]
            if not (page := body.get("nextPageToken")):
                return found
            params["pageToken"] = page
        # A partial list would make the sync delete events that do exist.
        raise GoogleError("too many events to sync")

    async def get_etag(self, access_token: str, event_id: str) -> str:
        return _etag((await self._api("GET", event_id, access_token)).json())

    async def insert_event(
        self, access_token: str, event_id: str, title: str, start: datetime, end: datetime
    ) -> str:
        body = {"id": event_id, "summary": title, **_times(start, end)}
        return _etag((await self._api("POST", "", access_token, json=body)).json())

    async def move_event(
        self, access_token: str, event_id: str, etag: str, start: datetime, end: datetime
    ) -> str:
        """Move an event unless someone changed it since we last saw it (then Refused 412)."""
        response = await self._api(
            "PATCH", event_id, access_token, json=_times(start, end), headers={"If-Match": etag}
        )
        return _etag(response.json())

    async def delete_event(self, access_token: str, event_id: str, etag: str | None) -> None:
        headers = {"If-Match": etag} if etag else None
        await self._api("DELETE", event_id, access_token, headers=headers)

    async def _api(
        self,
        method: str,
        event_id: str,
        access_token: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> httpx2.Response:
        url = f"{EVENTS_URL}/{quote(event_id, safe='')}" if event_id else EVENTS_URL
        return await self._send(
            method,
            url,
            headers={"Authorization": f"Bearer {access_token}", **(headers or {})},
            params=params,
            json=json,
        )

    async def _token(self, **fields: str) -> dict[str, Any]:
        secret = self._settings.google_client_secret
        response = await self._send(
            "POST",
            TOKEN_URL,
            data={
                "client_id": self._settings.google_client_id or "",
                "client_secret": secret.get_secret_value() if secret else "",
                **fields,
            },
        )
        body: dict[str, Any] = response.json()
        return body

    async def _send(self, method: str, url: str, **kwargs: Any) -> httpx2.Response:
        try:
            response = await self._http.request(method, url, **kwargs)
        except httpx2.HTTPError as error:
            raise GoogleError(type(error).__name__) from error
        if response.is_success:
            return response
        if url == TOKEN_URL and response.status_code == 400 and "invalid_grant" in response.text:
            raise AccessLost("access expired or was revoked")
        rate_limited = response.status_code == 403 and "ateLimitExceeded" in response.text
        if response.status_code in {401, 429} or response.status_code >= 500 or rate_limited:
            raise GoogleError(f"Google answered {response.status_code}")
        raise Refused(response.status_code)


def _times(start: datetime, end: datetime) -> dict[str, Any]:
    return {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()}}


def _etag(body: dict[str, Any]) -> str:
    etag: str = body["etag"]
    return etag


def _parse(item: dict[str, Any]) -> RemoteEvent | None:
    start, end = item.get("start", {}).get("dateTime"), item.get("end", {}).get("dateTime")
    if item.get("status") == "cancelled" or not start or not end:
        return None
    starts_at, ends_at = datetime.fromisoformat(start), datetime.fromisoformat(end)
    if ends_at <= starts_at:
        return None
    return RemoteEvent(
        id=item["id"],
        etag=item["etag"],
        title=(item.get("summary") or "Untitled event").strip()[:200] or "Untitled event",
        starts_at=starts_at,
        ends_at=ends_at,
    )
