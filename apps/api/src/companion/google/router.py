import secrets
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from companion.core.clock import Now
from companion.core.config import Settings, get_settings
from companion.core.db import Db
from companion.core.errors import NotFound
from companion.google import service
from companion.google.service import GoogleConnector
from companion.identity.service import CurrentUser

router = APIRouter(prefix="/v1/google", tags=["google"])

STATE_COOKIE = "companion_google_state"
COOKIE_PATH = "/api/v1/google"


class GoogleStatusOut(BaseModel):
    # "unavailable": this deployment has no Google credentials.
    status: Literal["unavailable", "disconnected", "connected", "needs_reconnect"]
    last_synced_at: datetime | None = None


def get_connector(request: Request) -> GoogleConnector:
    connector: GoogleConnector | None = request.app.state.google
    if connector is None:
        raise NotFound("Google Calendar is not set up on this server.")
    return connector


Connector = Annotated[GoogleConnector, Depends(get_connector)]


@router.get("")
async def get_google_status(request: Request, db: Db, user: CurrentUser) -> GoogleStatusOut:
    if request.app.state.google is None:
        return GoogleStatusOut(status="unavailable")
    account = await service.get_account(db, user.id)
    if account is None:
        return GoogleStatusOut(status="disconnected")
    return GoogleStatusOut(
        status="needs_reconnect" if account.needs_reconnect else "connected",
        last_synced_at=account.last_synced_at,
    )


@router.post("/connect")
async def connect_google(
    db: Db,
    user: CurrentUser,
    now: Now,
    connector: Connector,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RedirectResponse:
    """Submitted as a form, so the browser follows the redirect to Google."""
    state, url = await service.begin_sign_in(db, user.id, connector, now)
    response = RedirectResponse(url, status_code=303)
    # Ties the sign-in to this browser. It must be Lax: the visit back from Google is
    # cross-site, so the Strict session cookie is not sent with it.
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=int(service.SIGN_IN_TTL.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
    )
    return response


@router.get("/callback", include_in_schema=False)
async def google_callback(
    db: Db,
    now: Now,
    connector: Connector,
    state: str = "",
    code: str = "",
    expected_state: Annotated[str | None, Cookie(alias=STATE_COOKIE)] = None,
) -> RedirectResponse:
    connected = False
    # No code means the user pressed Cancel. A wrong state means someone else's sign-in link.
    if code and expected_state and secrets.compare_digest(state.encode(), expected_state.encode()):
        connected = await service.finish_sign_in(db, state, code, connector, now)
    response = RedirectResponse(
        f"/?google={'connected' if connected else 'failed'}", status_code=303
    )
    response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    return response


@router.delete("", status_code=204)
async def disconnect_google(db: Db, user: CurrentUser, connector: Connector) -> None:
    await service.disconnect(db, user.id, connector)
