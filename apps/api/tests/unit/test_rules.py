import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from companion.actions.payloads import (
    AddTask,
    CreateEvent,
    DraftMessage,
    ProposeMoveEvent,
    SetReminder,
)
from companion.assistant.proposer import Context, EventRef
from companion.assistant.rules import RuleProposer

IST = ZoneInfo("Asia/Kolkata")
REVIEW = EventRef(uuid.uuid4(), "Design review", datetime(2026, 12, 31, 15, 0, tzinfo=IST))
RAVI = EventRef(uuid.uuid4(), "Call with Ravi", datetime(2027, 1, 1, 11, 0, tzinfo=IST))
# Wednesday 30 December 2026, 10:00 in India.
CONTEXT = Context(now=datetime(2026, 12, 30, 4, 30, tzinfo=UTC), zone=IST, events=(REVIEW, RAVI))


def at(day: int, hour: int, minute: int = 0, month: int = 1, year: int = 2027) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=IST)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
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
            CreateEvent(title="Meeting with Neha", starts_at=at(4, 16)),
        ),
        (
            "parso shaam 6:30 baje Amit ke saath call hai",
            CreateEvent(title="Amit ke saath call", starts_at=at(1, 18, 30)),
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
    ],
)
async def test_understands(text: str, expected: object) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposal == expected


@pytest.mark.parametrize(
    "text",
    [
        "Hello there",
        "Move the dentist to Friday",
        "Move the call with Ravi",
        "Remind me to stretch",
        "Schedule a call at 4 pm",
    ],
)
async def test_asks_instead_of_guessing(text: str) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposal is None
    assert result.reply
