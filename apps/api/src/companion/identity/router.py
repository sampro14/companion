from datetime import datetime
from typing import Annotated
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, BaseModel

from companion.core.clock import Now
from companion.core.config import Settings, get_settings
from companion.core.db import Db
from companion.google.service import disconnect
from companion.identity.rate_limit import check_new_session, client_address
from companion.identity.service import (
    SESSION_COOKIE,
    CurrentUser,
    SessionToken,
    create_user,
    find_user,
)
from companion.planner.service import add_sample_events

router = APIRouter(prefix="/v1/session", tags=["session"])


def _known_timezone(name: str) -> str:
    if name not in available_timezones():
        raise ValueError("unknown IANA time zone")
    return name


class SessionIn(BaseModel):
    timezone: Annotated[str, AfterValidator(_known_timezone)] = "Asia/Kolkata"


class SessionOut(BaseModel):
    timezone: str
    expires_at: datetime


@router.post("")
async def start_session(
    body: SessionIn,
    request: Request,
    response: Response,
    db: Db,
    now: Now,
    settings: Annotated[Settings, Depends(get_settings)],
    token: SessionToken = None,
) -> SessionOut:
    """Return the current session, or create one with sample calendar events."""
    user = await find_user(db, token, now)
    if user is None:
        address = client_address(request, settings.trusted_proxies)
        await check_new_session(db, address, now, settings)
        user, new_token = await create_user(db, body.timezone, now, settings.session_ttl_days)
        add_sample_events(db, user, now)
        await db.commit()
        response.set_cookie(
            SESSION_COOKIE,
            new_token,
            max_age=settings.session_ttl_days * 86400,
            httponly=True,
            # Strict also blocks cross-site approval requests (CSRF).
            samesite="strict",
            secure=settings.is_production,
        )
    return SessionOut(timezone=user.timezone, expires_at=user.expires_at)


@router.delete("", status_code=204)
async def delete_session(request: Request, response: Response, db: Db, user: CurrentUser) -> None:
    """Delete the visitor and everything stored about them."""
    await disconnect(db, user.id, request.app.state.google)
    await db.delete(user)
    await db.commit()
    response.delete_cookie(SESSION_COOKIE)
