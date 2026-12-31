import uuid
from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints

from companion.actions.schemas import ActionOut
from companion.assistant import service
from companion.assistant.models import Message
from companion.assistant.proposer import Proposer
from companion.core.clock import Now
from companion.core.config import Settings, get_settings
from companion.core.db import Db
from companion.identity.service import CurrentUser

router = APIRouter(prefix="/v1/messages", tags=["messages"])


class MessageIn(BaseModel):
    client_id: uuid.UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class MessageOut(BaseModel):
    id: uuid.UUID
    text: str
    reply: str
    engine: str
    created_at: datetime
    action: ActionOut | None

    @classmethod
    def from_model(cls, message: Message, now: datetime) -> Self:
        return cls(
            id=message.id,
            text=message.text,
            reply=message.reply,
            engine=message.engine,
            created_at=message.created_at,
            action=ActionOut.from_model(message.action, now) if message.action else None,
        )


def get_proposer(request: Request) -> Proposer:
    proposer: Proposer = request.app.state.proposer
    return proposer


@router.post("")
async def send_message(
    body: MessageIn,
    db: Db,
    user: CurrentUser,
    now: Now,
    proposer: Annotated[Proposer, Depends(get_proposer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageOut:
    message = await service.handle_message(
        db, user, body.client_id, body.text, now, proposer, settings
    )
    return MessageOut.from_model(message, now)


@router.get("")
async def get_messages(db: Db, user: CurrentUser, now: Now) -> list[MessageOut]:
    return [MessageOut.from_model(m, now) for m in await service.list_messages(db, user.id)]
