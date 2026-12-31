"""The boundary between language understanding and everything else.

A proposer turns text into at most one proposal. It gets no database session and no way to
execute anything, so a wrong or manipulated model can only ever produce a card to dismiss.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from companion.actions.payloads import Proposal


@dataclass(frozen=True)
class EventRef:
    id: uuid.UUID
    title: str
    starts_at: datetime


@dataclass(frozen=True)
class Context:
    now: datetime
    zone: ZoneInfo
    events: tuple[EventRef, ...] = ()

    @property
    def local_now(self) -> datetime:
        return self.now.astimezone(self.zone)


@dataclass(frozen=True)
class Understanding:
    reply: str
    proposal: Proposal | None = None


PROPOSAL_REPLY = "Here's what I'd do. Nothing happens until you approve it."


class Proposer(Protocol):
    @property
    def name(self) -> str: ...

    async def understand(self, text: str, context: Context) -> Understanding: ...
