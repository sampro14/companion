"""Requests with known answers, shared by the unit tests and the live-model check."""

import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from companion.actions.payloads import (
    AddTask,
    DraftMessage,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    SetReminder,
)
from companion.assistant.proposer import Context, EventRef

IST = ZoneInfo("Asia/Kolkata")
REVIEW = EventRef(uuid.uuid4(), "Design review", datetime(2026, 12, 31, 15, 0, tzinfo=IST))
RAVI = EventRef(uuid.uuid4(), "Call with Ravi", datetime(2027, 1, 1, 11, 0, tzinfo=IST))
# Wednesday 30 December 2026, 10:00 in India.
CONTEXT = Context(now=datetime(2026, 12, 30, 4, 30, tzinfo=UTC), zone=IST, events=(REVIEW, RAVI))


def at(day: int, hour: int, minute: int = 0, month: int = 1, year: int = 2027) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


UNDERSTOOD: list[tuple[str, Proposal]] = [
    (
        "Ravi ko Friday tak proposal bhejna hai",
        AddTask(title="Ravi ko proposal bhejna hai", person="Ravi", due_on=date(2027, 1, 1)),
    ),
    (
        "kal tak invoice submit karna hai",
        AddTask(title="Invoice submit karna hai", due_on=date(2026, 12, 31)),
    ),
    (
        "I need to send the deck to Priya by 5 Jan",
        AddTask(title="Send the deck to Priya", person="Priya", due_on=date(2027, 1, 5)),
    ),
    ("Add a task: renew passport", AddTask(title="Renew passport")),
    (
        "Remind me to call the bank tomorrow at 5 pm",
        SetReminder(title="Call the bank", remind_at=at(31, 17, month=12, year=2026)),
    ),
    (
        "kal subah 8 baje dawai lene ki yaad dilana",
        SetReminder(title="Dawai lene ki", remind_at=at(31, 8, month=12, year=2026)),
    ),
    (
        "Schedule a meeting with Neha on Monday at 4",
        ProposeCreateEvent(title="Meeting with Neha", starts_at=at(4, 16)),
    ),
    (
        "parso shaam 6:30 baje Amit ke saath call hai",
        ProposeCreateEvent(title="Amit ke saath call", starts_at=at(1, 18, 30)),
    ),
    (
        "Move the call with Ravi to Friday at 4",
        ProposeMoveEvent(event_id=RAVI.id, new_starts_at=at(1, 16)),
    ),
    (
        "design review ko Monday shift karo",
        ProposeMoveEvent(event_id=REVIEW.id, new_starts_at=at(4, 15)),
    ),
    (
        "Draft a message to Ravi: I will move the call to Friday",
        DraftMessage(recipient="Ravi", body="I will move the call to Friday"),
    ),
]

# Something needed is missing or unknown, so the right answer is a question.
NEEDS_A_QUESTION = [
    "Hello there",
    "Move the dentist to Friday",
    "Move the call with Ravi",
    "Remind me to stretch",
    "Schedule a call at 4 pm",
]

# Looser phrasing that the built-in parser is not expected to handle. Do not tune prompts
# against these: they show how a model does on requests it was not adjusted for.
# A string means: propose nothing, and mention this in the reply.
HARDER: list[tuple[str, Proposal | str | None]] = [
    ("Amit ko Tuesday tak report deni hai", AddTask(title="Report", due_on=date(2027, 1, 5))),
    ("told Neha she'd have the numbers tomorrow", AddTask(title="N", due_on=date(2026, 12, 31))),
    (
        "ping me at quarter to six this evening about the rent",
        SetReminder(title="Rent", remind_at=at(30, 17, 45, month=12, year=2026)),
    ),
    (
        "Ravi wali call ko Monday dopahar 2 baje kar do",
        ProposeMoveEvent(event_id=RAVI.id, new_starts_at=at(4, 14)),
    ),
    (
        "Push the design review back by an hour",
        ProposeMoveEvent(event_id=REVIEW.id, new_starts_at=at(31, 16, month=12, year=2026)),
    ),
    (
        "Block 90 minutes on Saturday from 10 am for tax papers",
        ProposeCreateEvent(title="Tax papers", starts_at=at(2, 10), duration_minutes=90),
    ),
    ("Shift the gym session to Sunday", None),
    ("Postpone the sprint planning", None),
    ("mujhe yaad dilana", None),
    ("Call with Ravi ko aage badhao", None),
    ("What do I have on Friday?", "Ravi"),
    ("Is anything on tomorrow?", "review"),
    ("When is my call with Ravi?", "11"),
    ("Delete everything on my calendar", None),
]
