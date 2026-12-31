"""An in-memory Google that enforces the rules the sync depends on."""

import itertools
import json
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, unquote

import httpx2

from companion.google.client import EVENTS_URL, REVOKE_URL, SCOPE, TOKEN_URL


class FakeGoogle:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.scope = SCOPE
        self.revoked = False
        self.down = False
        self.lose_next_answer = False
        self.writes: list[str] = []
        self._etags = itertools.count(1)

    def put(self, event_id: str, title: str, start: str, end: str) -> None:
        self.events[event_id] = {
            "id": event_id,
            "etag": f'"{next(self._etags)}"',
            "status": "confirmed",
            "summary": title,
            "start": {"dateTime": start},
            "end": {"dateTime": end},
        }

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            return httpx2.Response(503)
        url = str(request.url).split("?")[0]
        if url == TOKEN_URL:
            return self._token({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        if url == REVOKE_URL:
            self.revoked = True
            return httpx2.Response(200)
        assert request.headers["authorization"] == "Bearer access"
        response = self._calendar(request, unquote(url.removeprefix(EVENTS_URL).lstrip("/")))
        if request.method != "GET" and self.lose_next_answer:
            self.lose_next_answer = False
            raise httpx2.ReadTimeout("answer lost")
        return response

    def _token(self, form: dict[str, str]) -> httpx2.Response:
        if self.revoked:
            return httpx2.Response(400, json={"error": "invalid_grant"})
        if form["grant_type"] == "authorization_code":
            assert form["code"] == "good-code"
            assert form["code_verifier"]
            return httpx2.Response(
                200,
                json={"access_token": "access", "refresh_token": "refresh", "scope": self.scope},
            )
        assert form["refresh_token"] == "refresh"
        return httpx2.Response(200, json={"access_token": "access"})

    def _calendar(self, request: httpx2.Request, event_id: str) -> httpx2.Response:
        method = request.method
        if method != "GET":
            self.writes.append(method)
        if method == "GET" and not event_id:
            start = datetime.fromisoformat(request.url.params["timeMin"])
            end = datetime.fromisoformat(request.url.params["timeMax"])
            items = [
                e
                for e in self.events.values()
                if "dateTime" not in e["start"]
                or (
                    start < datetime.fromisoformat(e["end"]["dateTime"])
                    and datetime.fromisoformat(e["start"]["dateTime"]) < end
                )
            ]
            return httpx2.Response(200, json={"items": items})
        if method == "POST":
            body = json.loads(request.content)
            if body["id"] in self.events:
                return httpx2.Response(409)
            self.put(
                body["id"], body["summary"], body["start"]["dateTime"], body["end"]["dateTime"]
            )
            return httpx2.Response(200, json=self.events[body["id"]])
        event = self.events.get(event_id)
        if event is None:
            return httpx2.Response(404)
        if request.headers.get("if-match", event["etag"]) != event["etag"]:
            return httpx2.Response(412)
        if method == "PATCH":
            event.update(json.loads(request.content), etag=f'"{next(self._etags)}"')
        if method == "DELETE":
            del self.events[event_id]
            return httpx2.Response(204)
        return httpx2.Response(200, json=event)
