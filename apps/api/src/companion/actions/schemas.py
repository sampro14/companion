import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel

from companion.actions.models import Action, ActionStatus
from companion.actions.payloads import Payload, payload_adapter


class ActionLogOut(BaseModel):
    status: ActionStatus
    at: datetime


class ActionOut(BaseModel):
    id: uuid.UUID
    status: ActionStatus
    payload: Payload
    failure_reason: str | None
    created_at: datetime
    expires_at: datetime
    log: list[ActionLogOut]

    @classmethod
    def from_model(cls, action: Action, now: datetime) -> Self:
        # Expiry is recorded when someone next acts on the proposal; show it straight away.
        expired = action.status == ActionStatus.PENDING and action.expires_at <= now
        return cls(
            id=action.id,
            status=ActionStatus.EXPIRED if expired else ActionStatus(action.status),
            payload=payload_adapter.validate_python(action.payload),
            failure_reason=action.failure_reason,
            created_at=action.created_at,
            expires_at=action.expires_at,
            log=[ActionLogOut(status=ActionStatus(e.status), at=e.at) for e in action.log],
        )
