import uuid

from fastapi import APIRouter

from companion.actions import service
from companion.actions.schemas import ActionOut
from companion.core.clock import Now
from companion.core.db import Db
from companion.identity.service import CurrentUser

router = APIRouter(prefix="/v1/actions", tags=["actions"])


@router.post("/{action_id}/approve")
async def approve(action_id: uuid.UUID, db: Db, user: CurrentUser, now: Now) -> ActionOut:
    return ActionOut.from_model(await service.approve(db, user.id, action_id, now), now)


@router.post("/{action_id}/reject")
async def reject(action_id: uuid.UUID, db: Db, user: CurrentUser, now: Now) -> ActionOut:
    return ActionOut.from_model(await service.reject(db, user.id, action_id, now), now)


@router.post("/{action_id}/undo")
async def undo(action_id: uuid.UUID, db: Db, user: CurrentUser, now: Now) -> ActionOut:
    return ActionOut.from_model(await service.undo(db, user.id, action_id, now), now)
