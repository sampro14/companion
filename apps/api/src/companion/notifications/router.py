from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from companion.core.clock import Now
from companion.core.config import Settings, get_settings
from companion.core.db import Db
from companion.core.errors import Conflict, NotFound
from companion.identity.service import CurrentUser
from companion.notifications.models import PushSubscription

router = APIRouter(prefix="/v1/push", tags=["push"])

MAX_DEVICES = 5
# Our server sends requests to these addresses, so accept only the real push services.
# Otherwise a visitor could aim the server at an internal address.
PUSH_HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
PUSH_HOST_SUFFIXES = (".push.apple.com", ".notify.windows.com", ".push.services.mozilla.com")


def _is_push_service(endpoint: str) -> str:
    url = urlsplit(endpoint)
    host = url.hostname or ""
    known = host in PUSH_HOSTS or host.endswith(PUSH_HOST_SUFFIXES)
    if url.scheme != "https" or url.netloc != host or not known:
        raise ValueError("not a known push service")
    return endpoint


Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+=*$")]


class PushConfigOut(BaseModel):
    # None when this deployment has no push keys.
    public_key: str | None


class SubscriptionKeys(BaseModel):
    p256dh: Annotated[Key, Field(max_length=200)]
    auth: Annotated[Key, Field(max_length=100)]


class SubscriptionIn(BaseModel):
    endpoint: Annotated[str, Field(max_length=2000), AfterValidator(_is_push_service)]
    keys: SubscriptionKeys


@router.get("")
async def get_push_config(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PushConfigOut:
    return PushConfigOut(public_key=settings.vapid_public_key if settings.push_enabled else None)


@router.post("", status_code=204)
async def subscribe_to_push(
    body: SubscriptionIn,
    db: Db,
    user: CurrentUser,
    now: Now,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if not settings.push_enabled:
        raise NotFound("Notifications are not set up on this server.")
    others = await db.scalar(
        select(func.count())
        .select_from(PushSubscription)
        .where(PushSubscription.user_id == user.id, PushSubscription.endpoint != body.endpoint)
    )
    if (others or 0) >= MAX_DEVICES:
        raise Conflict("You already get notifications on the maximum number of devices.")
    values = {"user_id": user.id, "p256dh": body.keys.p256dh, "auth": body.keys.auth}
    await db.execute(
        insert(PushSubscription)
        .values(endpoint=body.endpoint, created_at=now, **values)
        # A browser that starts a new session keeps its address; the newest session owns it.
        .on_conflict_do_update(index_elements=["endpoint"], set_=values)
    )
    await db.commit()


class UnsubscribeIn(BaseModel):
    endpoint: str


@router.post("/unsubscribe", status_code=204)
async def unsubscribe_from_push(body: UnsubscribeIn, db: Db, user: CurrentUser) -> None:
    await db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == body.endpoint, PushSubscription.user_id == user.id
        )
    )
    await db.commit()
