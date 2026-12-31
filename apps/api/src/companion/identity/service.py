import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from companion.core.clock import Now
from companion.core.db import Db
from companion.core.errors import Unauthenticated
from companion.identity.models import User

SESSION_COOKIE = "companion_session"

SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def find_user(db: AsyncSession, token: str | None, now: datetime) -> User | None:
    if not token:
        return None
    user: User | None = await db.scalar(
        select(User).where(User.token_hash == _hash(token), User.expires_at > now)
    )
    return user


async def create_user(
    db: AsyncSession, timezone: str, now: datetime, ttl_days: int
) -> tuple[User, str]:
    """Create a visitor and return the only copy of their token. The caller commits."""
    # Expired visitors go here instead of in a scheduled job; cascades remove their data.
    await db.execute(delete(User).where(User.expires_at <= now))
    token = secrets.token_urlsafe(32)
    user = User(
        token_hash=_hash(token), timezone=timezone, expires_at=now + timedelta(days=ttl_days)
    )
    db.add(user)
    await db.flush()
    return user, token


async def current_user(db: Db, now: Now, token: SessionToken = None) -> User:
    user = await find_user(db, token, now)
    if user is None:
        raise Unauthenticated("Start a session first.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
