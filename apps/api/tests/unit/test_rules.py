from datetime import date

import pytest

from companion.actions.payloads import AddTask, ProposeCreateEvent
from companion.assistant.rules import RuleProposer
from evals.cases import CONTEXT, NEEDS_A_QUESTION, UNDERSTOOD, at


@pytest.mark.parametrize(("text", "expected"), UNDERSTOOD)
async def test_understands(text: str, expected: object) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposals == (expected,)


@pytest.mark.parametrize("text", NEEDS_A_QUESTION)
async def test_asks_instead_of_guessing(text: str) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposals == ()
    assert result.reply


async def test_two_requests_in_one_sentence() -> None:
    result = await RuleProposer().understand(
        "Ravi ko Friday tak proposal bhejna hai, aur Monday ko Ravi ke saath call rakho", CONTEXT
    )
    assert result.proposals == (
        AddTask(title="Ravi ko proposal bhejna hai", person="Ravi", due_on=date(2027, 1, 1)),
        # No time was given, so it takes the first free one.
        ProposeCreateEvent(title="Ravi ke saath call", starts_at=at(4, 9)),
    )


async def test_and_between_names_does_not_split_an_event() -> None:
    result = await RuleProposer().understand(
        "Schedule a call with Ravi and Neha on Monday at 4", CONTEXT
    )
    assert result.proposals == (
        ProposeCreateEvent(title="Call with Ravi and Neha", starts_at=at(4, 16)),
    )


async def test_a_clash_moves_to_the_nearest_free_time_and_says_so() -> None:
    result = await RuleProposer().understand("Schedule a call with Amit tomorrow at 3 pm", CONTEXT)
    assert result.proposals == (
        ProposeCreateEvent(title="Call with Amit", starts_at=at(31, 14, 30, month=12, year=2026)),
    )
    assert [s.text for s in result.steps if s.important] == [
        "3:00 pm on Thursday 31 December clashes with “Design review”."
    ]


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        (
            "Kal mere calendar mein kya kya hai?",
            "On Thursday 31 December: Design review at 3:00 pm.",
        ),
        ("What's on Monday?", "Nothing on Monday 4 January."),
    ],
)
async def test_says_what_is_on_a_day(text: str, reply: str) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert (result.reply, result.proposals) == (reply, ())
    assert result.steps[0].text.startswith("Checked ")


@pytest.mark.parametrize("text", ["Ravi ka budget kitna hai?", "ravi ka budget kitna hai"])
async def test_a_question_is_not_a_task(text: str) -> None:
    assert (await RuleProposer().understand(text, CONTEXT)).proposals == ()
