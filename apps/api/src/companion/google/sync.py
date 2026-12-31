"""Keeps approved changes and Google Calendar in step. Runs only in the worker.

Push sends the current state of each pending event, so repeating it after a crash is safe.
Pull then copies Google's events here, leaving pending ones alone until they are pushed.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from companion.google.client import AccessLost, GoogleClient, GoogleError, Refused
from companion.google.models import GoogleAccount
from companion.google.service import GoogleConnector
from companion.planner.models import CalendarEvent, SyncState

logger = logging.getLogger(__name__)

PULL_WINDOW = timedelta(days=60)
GONE = {404, 410}


async def sync_google(
    sessions: async_sessionmaker[AsyncSession], connector: GoogleConnector, now: datetime
) -> None:
    """Sync every account that has something to push or has not been pulled for a while."""
    stale = now - timedelta(minutes=connector.settings.google_sync_minutes)
    pending = exists().where(
        CalendarEvent.user_id == GoogleAccount.user_id,
        CalendarEvent.sync_state == SyncState.PENDING,
    )
    async with sessions() as db:
        user_ids = await db.scalars(
            select(GoogleAccount.user_id).where(
                GoogleAccount.needs_reconnect.is_(False),
                or_(
                    GoogleAccount.last_synced_at.is_(None),
                    GoogleAccount.last_synced_at <= stale,
                    pending,
                ),
            )
        )
        due = list(user_ids)
    for user_id in due:
        async with sessions() as db:
            try:
                await _sync_account(db, user_id, connector, now)
            except AccessLost:
                await db.rollback()
                await db.execute(
                    update(GoogleAccount)
                    .where(GoogleAccount.user_id == user_id)
                    .values(needs_reconnect=True)
                )
                await db.commit()
            except GoogleError as error:
                # Pending events stay pending, so the next round tries again.
                logger.warning("google_sync_failed", extra={"fields": {"error": str(error)}})


async def _sync_account(
    db: AsyncSession, user_id: uuid.UUID, connector: GoogleConnector, now: datetime
) -> None:
    account = await db.get(GoogleAccount, user_id)
    if account is None:
        return
    refresh_token = connector.read_token(account)
    if refresh_token is None:
        raise AccessLost("the stored token cannot be read with the current secret key")
    # Never hold a transaction open while waiting for Google.
    await db.commit()
    token = await connector.client.access_token(refresh_token)

    pending = list(
        await db.scalars(
            select(CalendarEvent)
            .where(CalendarEvent.user_id == user_id, CalendarEvent.sync_state == SyncState.PENDING)
            .order_by(CalendarEvent.created_at)
        )
    )
    await db.commit()
    for event in pending:
        await _push(db, connector.client, token, event)
    await _pull(db, connector.client, token, user_id, now)


async def _push(db: AsyncSession, google: GoogleClient, token: str, event: CalendarEvent) -> None:
    google_id = event.google_event_id
    if google_id is None:
        return
    etag = event.google_etag
    state = SyncState.SYNCED
    try:
        if event.deleted_at is not None:
            try:
                await google.delete_event(token, google_id, etag)
            except Refused as refused:
                if refused.status not in GONE:
                    raise
            await db.execute(delete(CalendarEvent).where(CalendarEvent.id == event.id))
            await db.commit()
            return
        if etag is None:
            try:
                etag = await google.insert_event(
                    token, google_id, event.title, event.starts_at, event.ends_at
                )
            except Refused as refused:
                if refused.status != 409:
                    raise
                # An earlier attempt got through but its answer was lost. Learn the etag now;
                # the next round sends anything that changed since.
                etag = await google.get_etag(token, google_id)
                state = SyncState.PENDING
        else:
            etag = await google.move_event(token, google_id, etag, event.starts_at, event.ends_at)
    except Refused as refused:
        # Most often 412: the event was changed in Google. Google's version wins.
        logger.info("google_push_refused", extra={"fields": {"status": refused.status}})
        state = SyncState.FAILED

    await db.execute(
        update(CalendarEvent).where(CalendarEvent.id == event.id).values(google_etag=etag)
    )
    # If the user changed the event while we were sending it, it stays pending.
    await db.execute(
        update(CalendarEvent)
        .where(CalendarEvent.id == event.id, CalendarEvent.revision == event.revision)
        .values(
            sync_state=state,
            # A delete that Google refused must become visible again.
            deleted_at=None if state == SyncState.FAILED else CalendarEvent.deleted_at,
        )
    )
    await db.commit()


async def _pull(
    db: AsyncSession, google: GoogleClient, token: str, user_id: uuid.UUID, now: datetime
) -> None:
    window_end = now + PULL_WINDOW
    # Anything approved while Google is answering is marked pending, so it is skipped below.
    remote = await google.list_events(token, now, window_end)

    # Hold the account row so that a disconnect can't leave copied events behind.
    account = await db.get(GoogleAccount, user_id, with_for_update=True, populate_existing=True)
    if account is None:
        return
    for item in remote:
        values = {
            "title": item.title,
            "starts_at": item.starts_at,
            "ends_at": item.ends_at,
            "google_etag": item.etag,
        }
        await db.execute(
            insert(CalendarEvent)
            .values(
                id=uuid.uuid4(),
                user_id=user_id,
                google_event_id=item.id,
                sync_state=SyncState.SYNCED,
                **values,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "google_event_id"],
                set_=values,
                where=CalendarEvent.sync_state != SyncState.PENDING,
            )
        )
    await db.execute(
        delete(CalendarEvent).where(
            CalendarEvent.user_id == user_id,
            # Only judge events Google has confirmed and the listing would have included.
            CalendarEvent.google_etag.is_not(None),
            CalendarEvent.starts_at >= now,
            CalendarEvent.starts_at < window_end,
            CalendarEvent.google_event_id.not_in([item.id for item in remote]),
            CalendarEvent.sync_state != SyncState.PENDING,
        )
    )
    account.last_synced_at = now
    await db.commit()
