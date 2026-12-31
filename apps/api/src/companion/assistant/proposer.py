"""The boundary between language understanding and everything else.

A proposer turns text into proposals. It works on a read-only snapshot and gets no database
session or way to execute anything, so a wrong or manipulated model can only ever produce
cards to dismiss.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from companion.actions.payloads import Proposal


@dataclass(frozen=True)
class EventRef:
    id: uuid.UUID
    title: str
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class TaskRef:
    title: str
    person: str | None
    due_on: date | None


@dataclass(frozen=True)
class FactRef:
    id: uuid.UUID
    text: str
    saved_at: datetime
    # Set if the user changed the wording themselves.
    edited_at: datetime | None = None


@dataclass(frozen=True)
class Turn:
    """An earlier exchange, so that a short answer like "Monday" makes sense."""

    text: str
    reply: str


@dataclass(frozen=True)
class Context:
    now: datetime
    zone: ZoneInfo
    events: tuple[EventRef, ...] = ()
    tasks: tuple[TaskRef, ...] = ()
    history: tuple[Turn, ...] = ()
    facts: tuple[FactRef, ...] = ()

    @property
    def local_now(self) -> datetime:
        return self.now.astimezone(self.zone)


@dataclass(frozen=True)
class Step:
    """Something the assistant checked or found, in our words and not the model's."""

    text: str
    # Changed the outcome, so the user should notice it (and hear it, on earbuds).
    important: bool = False


@dataclass(frozen=True)
class Understanding:
    reply: str
    proposals: tuple[Proposal, ...] = ()
    steps: tuple[Step, ...] = ()


PROPOSAL_REPLY = "Here's what I'd do. Nothing happens until you approve it."


class Proposer(Protocol):
    @property
    def name(self) -> str: ...

    async def understand(self, text: str, context: Context) -> Understanding: ...
