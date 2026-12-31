import contextlib
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from companion.core.config import Settings
from companion.core.crypto import decrypt, encrypt
from companion.google.client import GoogleClient, GoogleError
from companion.google.models import GoogleAccount, GoogleSignIn
from companion.planner.models import CalendarEvent

SIGN_IN_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class GoogleConnector:
    """The client plus what is needed to store and read tokens."""

    client: GoogleClient
    settings: Settings

    def read_token(self, account: GoogleAccount) -> str | None:
        return decrypt(account.refresh_token_encrypted, self.settings.secret_key)


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


async def is_connected(db: AsyncSession, user_id: uuid.UUID) -> bool:
    return await db.get(GoogleAccount, user_id) is not None


async def begin_sign_in(
    db: AsyncSession, user_id: uuid.UUID, connector: GoogleConnector, now: datetime
) -> tuple[str, str]:
    """Return the state and the Google page to send the user to."""
    await db.execute(delete(GoogleSignIn).where(GoogleSignIn.expires_at <= now))
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    db.add(
        GoogleSignIn(
            state_hash=_hash(state),
            user_id=user_id,
            code_verifier=verifier,
            expires_at=now + SIGN_IN_TTL,
        )
    )
    await db.commit()
    return state, connector.client.authorize_url(state, verifier)


async def finish_sign_in(
    db: AsyncSession, state: str, code: str, connector: GoogleConnector, now: datetime
) -> bool:
    """Store the account for whoever started this sign-in. Each state works once."""
    started = (
        await db.execute(
            delete(GoogleSignIn)
            .where(GoogleSignIn.state_hash == _hash(state), GoogleSignIn.expires_at > now)
            .returning(GoogleSignIn.user_id, GoogleSignIn.code_verifier)
        )
    ).one_or_none()
    await db.commit()
    if started is None:
        return False
    try:
        refresh_token = await connector.client.exchange_code(code, started.code_verifier)
    except GoogleError:
        return False
    # Reconnecting after access expired keeps changes that are still waiting to be saved.
    previous = await db.get(GoogleAccount, started.user_id)
    if previous is None:
        await _forget_events(db, started.user_id)
        await db.execute(
            delete(CalendarEvent).where(
                CalendarEvent.user_id == started.user_id, CalendarEvent.is_sample
            )
        )
    await db.merge(
        GoogleAccount(
            user_id=started.user_id,
            refresh_token_encrypted=encrypt(refresh_token, connector.settings.secret_key),
            connected_at=now,
            last_synced_at=None,
            needs_reconnect=False,
        )
    )
    await db.commit()
    return True


async def disconnect(
    db: AsyncSession, user_id: uuid.UUID, connector: GoogleConnector | None
) -> None:
    """Forget the account and our copies of its events. Events in Google are not touched."""
    account = await db.get(GoogleAccount, user_id)
    if account is None:
        return
    refresh_token = connector.read_token(account) if connector else None
    await db.delete(account)
    await _forget_events(db, user_id)
    await db.commit()
    if connector and refresh_token:
        # Our copy is already gone. If Google can't be reached, the user can still revoke
        # access from their Google account page.
        with contextlib.suppress(GoogleError):
            await connector.client.revoke(refresh_token)


async def get_account(db: AsyncSession, user_id: uuid.UUID) -> GoogleAccount | None:
    account: GoogleAccount | None = await db.scalar(
        select(GoogleAccount).where(GoogleAccount.user_id == user_id)
    )
    return account


async def _forget_events(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        delete(CalendarEvent).where(
            CalendarEvent.user_id == user_id, CalendarEvent.google_event_id.is_not(None)
        )
    )
