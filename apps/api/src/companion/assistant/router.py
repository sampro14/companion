import uuid
from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from pydantic import BaseModel, StringConstraints

from companion.actions.schemas import ActionOut
from companion.assistant import service
from companion.assistant.models import Message
from companion.assistant.proposer import PROPOSAL_REPLY, Proposer
from companion.assistant.transcriber import MAX_BYTES, Transcriber, check_recording
from companion.core.clock import Now
from companion.core.config import Settings, get_settings
from companion.core.db import Db
from companion.core.errors import NotFound
from companion.identity.service import CurrentUser

router = APIRouter(prefix="/v1/messages", tags=["messages"])


class MessageIn(BaseModel):
    client_id: uuid.UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class StepOut(BaseModel):
    text: str
    important: bool


class MessageOut(BaseModel):
    id: uuid.UUID
    text: str
    reply: str
    follow_up: str
    """What the reply says beyond introducing the proposals, for devices that only speak."""
    engine: str
    created_at: datetime
    steps: list[StepOut]
    actions: list[ActionOut]

    @classmethod
    def from_model(cls, message: Message, now: datetime) -> Self:
        return cls(
            id=message.id,
            text=message.text,
            reply=message.reply,
            follow_up=message.reply.removeprefix(PROPOSAL_REPLY).strip() if message.actions else "",
            engine=message.engine,
            created_at=message.created_at,
            steps=[StepOut.model_validate(step) for step in message.steps],
            actions=[ActionOut.from_model(action, now) for action in message.actions],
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


class VoiceStatusOut(BaseModel):
    available: bool


@router.get("/voice")
async def get_voice_status(request: Request, user: CurrentUser) -> VoiceStatusOut:
    return VoiceStatusOut(available=request.app.state.transcriber is not None)


@router.post("/voice")
async def send_recording(
    client_id: Annotated[uuid.UUID, Form()],
    audio: UploadFile,
    request: Request,
    db: Db,
    user: CurrentUser,
    now: Now,
    proposer: Annotated[Proposer, Depends(get_proposer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageOut:
    """The text is empty in the response if nothing was said."""
    transcriber: Transcriber | None = request.app.state.transcriber
    if transcriber is None:
        raise NotFound("Voice is not set up on this server.")
    wav = await audio.read(MAX_BYTES + 1)
    check_recording(wav)
    message = await service.handle_recording(
        db, user, client_id, wav, now, transcriber, proposer, settings
    )
    return MessageOut.from_model(message, now)
