import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from companion.core.errors import Conflict, NotFound
from companion.memory.models import Fact

MAX_FACTS = 50


async def list_facts(db: AsyncSession, user_id: uuid.UUID) -> list[Fact]:
    """What is currently remembered, newest first."""
    rows = await db.scalars(
        select(Fact)
        .where(Fact.user_id == user_id, Fact.replaced_at.is_(None))
        .order_by(Fact.created_at.desc(), Fact.id)
        .limit(MAX_FACTS)
    )
    return list(rows)


async def find_fact(
    db: AsyncSession, user_id: uuid.UUID, fact_id: uuid.UUID, *, lock: bool = False
) -> Fact | None:
    """A fact that is still current."""
    query = select(Fact).where(
        Fact.id == fact_id, Fact.user_id == user_id, Fact.replaced_at.is_(None)
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    fact: Fact | None = await db.scalar(query)
    return fact


async def remember(
    db: AsyncSession,
    user_id: uuid.UUID,
    text: str,
    now: datetime,
    *,
    message_id: uuid.UUID | None,
    replaces: uuid.UUID | None,
    replaces_text: str | None,
) -> dict[str, Any]:
    """Save an approved fact. The caller commits."""
    if replaces is not None:
        old = await find_fact(db, user_id, replaces, lock=True)
        if old is None or old.text != replaces_text:
            raise Conflict("The saved fact has changed since. Tell me the new one again.")
        old.replaced_at = now
    elif len(await list_facts(db, user_id)) >= MAX_FACTS:
        raise Conflict("Memory is full. Delete something from it first.")
    fact = Fact(
        user_id=user_id, text=text, message_id=message_id, replaces_id=replaces, created_at=now
    )
    db.add(fact)
    await db.flush()
    return {"record_id": str(fact.id)}


async def undo_remember(db: AsyncSession, user_id: uuid.UUID, fact_id: uuid.UUID) -> None:
    fact = await find_fact(db, user_id, fact_id, lock=True)
    if fact is None:
        raise Conflict("There is nothing left to undo.")
    if fact.replaces_id is not None and (old := await db.get(Fact, fact.replaces_id)):
        old.replaced_at = None
    await db.delete(fact)
    await db.flush()


async def edit_fact(
    db: AsyncSession, user_id: uuid.UUID, fact_id: uuid.UUID, text: str, now: datetime
) -> Fact:
    fact = await find_fact(db, user_id, fact_id, lock=True)
    if fact is None:
        raise NotFound("That fact is no longer saved.")
    if text != fact.text:
        fact.text = text
        fact.edited_at = now
    await db.commit()
    return fact


async def delete_fact(db: AsyncSession, user_id: uuid.UUID, fact_id: uuid.UUID) -> None:
    """Delete a fact and the older versions it replaced, so none of them comes back."""
    fact = await find_fact(db, user_id, fact_id, lock=True)
    if fact is None:
        raise NotFound("That fact is no longer saved.")
    while fact is not None:
        older = await db.get(Fact, fact.replaces_id) if fact.replaces_id else None
        await db.delete(fact)
        await db.flush()
        fact = older
    await db.commit()
