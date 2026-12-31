import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from companion.assistant.models import Message
from companion.core.clock import Now
from companion.core.db import Db
from companion.identity.service import CurrentUser
from companion.memory import service

router = APIRouter(prefix="/v1/memory", tags=["memory"])


class FactOut(BaseModel):
    id: uuid.UUID
    text: str
    saved_at: datetime
    edited_at: datetime | None
    said: str | None
    """The user's own words that the fact came from."""


class FactIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


@router.get("")
async def get_memory(db: Db, user: CurrentUser) -> list[FactOut]:
    facts = await service.list_facts(db, user.id)
    sources = await db.execute(
        select(Message.id, Message.text).where(Message.id.in_([f.message_id for f in facts]))
    )
    said = {row.id: row.text for row in sources}
    return [
        FactOut(
            id=fact.id,
            text=fact.text,
            saved_at=fact.created_at,
            edited_at=fact.edited_at,
            said=said.get(fact.message_id) if fact.message_id else None,
        )
        for fact in facts
    ]


@router.patch("/{fact_id}", status_code=204)
async def edit_fact(fact_id: uuid.UUID, body: FactIn, db: Db, user: CurrentUser, now: Now) -> None:
    await service.edit_fact(db, user.id, fact_id, body.text, now)


@router.delete("/{fact_id}", status_code=204)
async def delete_fact(fact_id: uuid.UUID, db: Db, user: CurrentUser) -> None:
    await service.delete_fact(db, user.id, fact_id)
