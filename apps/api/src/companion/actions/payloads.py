"""The six things the assistant may propose. There is deliberately no generic action type."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter

Title = Annotated[str, Field(min_length=1, max_length=200)]
# "companion" is the built-in calendar.
Calendar = Literal["companion", "google"]
AllowClash = Annotated[
    bool, Field(description="Only true if the user said to keep this time despite a clash.")
]
Fact = Annotated[
    str,
    Field(min_length=1, max_length=300, description="One short sentence in the user's own words."),
]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class AddTask(_Payload):
    """Add a to-do item, such as something the user promised to do."""

    kind: Literal["add_task"] = "add_task"
    title: Title
    person: Name | None = Field(default=None, description="Who the task is for, if anyone.")
    due_on: date | None = None


class ProposeCreateEvent(_Payload):
    """Put a new event on the user's calendar."""

    kind: Literal["create_event"] = "create_event"
    title: Title
    starts_at: AwareDatetime
    duration_minutes: int = Field(default=30, ge=5, le=1440)
    allow_clash: AllowClash = False


class CreateEvent(ProposeCreateEvent):
    """An event as stored: the server adds which calendar it goes to and what it overlaps."""

    calendar: Calendar = "companion"
    clashes_with: tuple[str, ...] = ()


class SetReminder(_Payload):
    """Remind the user about something at a given time."""

    kind: Literal["set_reminder"] = "set_reminder"
    title: Title
    remind_at: AwareDatetime


class DraftMessage(_Payload):
    """Write a message for the user to send themselves. It is never sent automatically."""

    kind: Literal["draft_message"] = "draft_message"
    recipient: Name
    body: Annotated[str, Field(min_length=1, max_length=2000)]


class ProposeMoveEvent(_Payload):
    """Move an existing calendar event to a new start time."""

    kind: Literal["move_event"] = "move_event"
    event_id: uuid.UUID
    new_starts_at: AwareDatetime
    allow_clash: AllowClash = False


class MoveEvent(ProposeMoveEvent):
    """A move as stored: the server adds what the event looked like when it was proposed."""

    event_title: Title
    current_starts_at: AwareDatetime
    calendar: Calendar = "companion"
    clashes_with: tuple[str, ...] = ()


class ProposeRemember(_Payload):
    """Save a fact the user stated, to answer questions later. Not for things to do."""

    kind: Literal["remember"] = "remember"
    text: Fact
    replaces: uuid.UUID | None = Field(
        default=None, description="The id of the saved fact this corrects, if there is one."
    )


class Remember(ProposeRemember):
    """A fact as stored: the server adds the wording it replaces."""

    replaces_text: Fact | None = None


# What a model may ask for.
Proposal = (
    AddTask | ProposeCreateEvent | ProposeMoveEvent | SetReminder | DraftMessage | ProposeRemember
)
PROPOSAL_TYPES: tuple[type[Proposal], ...] = (
    AddTask,
    ProposeCreateEvent,
    ProposeMoveEvent,
    SetReminder,
    DraftMessage,
    ProposeRemember,
)

# What is stored, shown to the user and executed.
Payload = Annotated[
    AddTask | CreateEvent | MoveEvent | SetReminder | DraftMessage | Remember,
    Field(discriminator="kind"),
]
payload_adapter: TypeAdapter[Payload] = TypeAdapter(Payload)
