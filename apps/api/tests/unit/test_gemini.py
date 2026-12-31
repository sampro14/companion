from dataclasses import replace
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx2
import pytest
from google import genai
from google.genai import types

from companion.actions.payloads import AddTask, ProposeCreateEvent
from companion.assistant.gemini import MAX_ROUNDS, GeminiProposer
from companion.assistant.proposer import PROPOSAL_REPLY, Context, FactRef, Turn
from companion.core.errors import ModelUnavailable
from evals import cases

CONTEXT = Context(now=datetime(2026, 12, 30, 4, 30, tzinfo=UTC), zone=ZoneInfo("Asia/Kolkata"))


def proposer(**mock: Any) -> tuple[GeminiProposer, AsyncMock]:
    generate = AsyncMock(**mock)
    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    return GeminiProposer(client, "test-model", 1), generate  # type: ignore[arg-type]


def response(*calls: tuple[str, dict[str, Any]], text: str | None = None) -> Any:
    parts = [types.Part(function_call=types.FunctionCall(name=n, args=a)) for n, a in calls]
    if text:
        parts.append(types.Part(text=text))
    content = types.Content(role="model", parts=parts)
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


async def test_function_call_becomes_a_typed_proposal() -> None:
    gemini, generate = proposer(
        return_value=response(("add_task", {"title": "Send proposal", "due_on": "2027-01-01"}))
    )
    result = await gemini.understand("…", CONTEXT)

    assert result.proposals == (AddTask(title="Send proposal", due_on=date(2027, 1, 1)),)
    assert generate.call_count == 1
    config = generate.call_args.kwargs["config"]
    assert "2026-12-30T10:00+05:30" in config.system_instruction
    names = {d.name for d in config.tools[0].function_declarations}
    assert names == {
        "add_task",
        "create_event",
        "move_event",
        "set_reminder",
        "draft_message",
        "remember",
        "check_day",
        "list_tasks",
        "answer_from_memory",
    }


@pytest.mark.parametrize(
    "call",
    [
        ("delete_everything", {}),
        ("add_task", {"title": ""}),
        ("add_task", {"title": "ok", "approved": True}),
        ("create_event", {"title": "No offset", "starts_at": "2027-01-01T10:00:00"}),
    ],
)
async def test_invalid_calls_never_become_proposals(call: tuple[str, dict[str, Any]]) -> None:
    gemini, generate = proposer(return_value=response(call))
    result = await gemini.understand("…", CONTEXT)
    assert result.proposals == ()
    # It gets a few chances to correct itself, then stops.
    assert generate.call_count == MAX_ROUNDS


async def test_plain_text_is_only_a_reply() -> None:
    gemini, _ = proposer(return_value=response(text="Which day?"))
    result = await gemini.understand("…", CONTEXT)
    assert (result.reply, result.proposals) == ("Which day?", ())


async def test_network_failure_is_reported_as_unavailable() -> None:
    # A real client and a closed port, so this fails if the SDK changes its HTTP library.
    client = genai.Client(
        api_key="unused",
        http_options=types.HttpOptions(
            base_url="http://127.0.0.1:9",
            # By default the SDK retries for about ten seconds, which can hit the timeout below.
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    with pytest.raises(ModelUnavailable) as raised:
        await GeminiProposer(client, "test-model", 10).understand("…", CONTEXT)
    assert not isinstance(raised.value.__cause__, TimeoutError)


def create(start: str, title: str = "Call") -> tuple[str, dict[str, Any]]:
    return ("create_event", {"title": title, "starts_at": f"{start}:00+05:30"})


def tool_results(generate: AsyncMock) -> list[dict[str, Any]]:
    """What the model was told in the last round."""
    parts = generate.call_args.kwargs["contents"][-1].parts
    return [part.function_response.response for part in parts]


async def test_a_refused_time_is_corrected_and_accepted_work_is_kept() -> None:
    gemini, generate = proposer(
        side_effect=[
            # The design review is from 15:00 to 16:00.
            response(("add_task", {"title": "Invoice"}), create("2026-12-31T15:00")),
            response(create("2026-12-31T16:00")),
        ]
    )
    result = await gemini.understand("…", cases.CONTEXT)
    accepted, refused = tool_results(generate)
    assert accepted == {"accepted": True}
    assert "Design review" in refused["refused"]
    assert refused["nearest_free_times"][0] == "2026-12-31T14:30:00+05:30"
    assert result.proposals == (
        AddTask(title="Invoice"),
        ProposeCreateEvent(title="Call", starts_at=cases.at(31, 16, month=12, year=2026)),
    )
    assert [step.important for step in result.steps] == [True]
    assert result.reply == PROPOSAL_REPLY


async def test_can_look_at_a_day_before_proposing() -> None:
    gemini, generate = proposer(
        side_effect=[
            response(("check_day", {"day": "2026-12-31", "duration_minutes": 60})),
            response(create("2026-12-31T09:00")),
        ]
    )
    result = await gemini.understand("…", cases.CONTEXT)
    [day] = tool_results(generate)
    assert day["events"] == ["3:00 pm Design review"]
    assert day["free_times"][0] == "2026-12-31T09:00:00+05:30"
    assert "2026-12-31T14:30:00+05:30" not in day["free_times"]
    assert [step.text for step in result.steps] == ["Checked Thursday 31 December: 1 event."]
    assert len(result.proposals) == 1


@pytest.mark.parametrize("day", [None, "tomorrow", 5])
async def test_bad_tool_arguments_do_not_crash(day: Any) -> None:
    gemini, _ = proposer(
        side_effect=[response(("check_day", {"day": day})), response(text="Which day?")]
    )
    assert (await gemini.understand("…", CONTEXT)).reply == "Which day?"


async def test_an_outage_midway_keeps_what_was_accepted() -> None:
    gemini, _ = proposer(
        side_effect=[
            response(("add_task", {"title": "Invoice"}), create("2026-12-31T15:00")),
            httpx2.ConnectError("down"),
        ]
    )
    result = await gemini.understand("…", cases.CONTEXT)
    assert result.proposals == (AddTask(title="Invoice"),)
    assert "couldn't finish the rest" in result.reply


async def test_earlier_turns_are_sent_in_order() -> None:
    gemini, generate = proposer(return_value=response(text="ok"))
    history = (Turn("Schedule a call at 4", "Which day?"),)
    await gemini.understand("Monday", replace(CONTEXT, history=history))
    contents = generate.call_args.kwargs["contents"]
    assert [(c.role, c.parts[0].text) for c in contents] == [
        ("user", "Schedule a call at 4"),
        ("model", "Which day?"),
        ("user", "Monday"),
    ]


BUDGET = FactRef(uuid4(), "Ravi ka budget 5 lakh hai", datetime(2026, 12, 29, 6, 0, tzinfo=UTC))
REMEMBERING = replace(CONTEXT, facts=(BUDGET,))


async def test_an_answer_from_memory_shows_the_saved_fact_and_when_it_was_saved() -> None:
    gemini, generate = proposer(
        return_value=response(
            ("answer_from_memory", {"fact_ids": [str(BUDGET.id)], "answer": "5 lakh"})
        )
    )
    result = await gemini.understand("Ravi ka budget kitna tha?", REMEMBERING)
    assert result.reply == "5 lakh. You told me yesterday."
    assert [s.text for s in result.steps] == ["From your memory: “Ravi ka budget 5 lakh hai”"]
    assert result.proposals == ()
    assert generate.call_count == 1


async def test_an_answer_must_name_a_fact_that_exists() -> None:
    gemini, _ = proposer(
        side_effect=[
            response(("answer_from_memory", {"fact_ids": [str(uuid4())], "answer": "9 lakh."})),
            response(text="I don't have that saved."),
        ]
    )
    result = await gemini.understand("Amit ka budget kitna hai?", REMEMBERING)
    assert (result.reply, result.steps) == ("I don't have that saved.", ())


async def test_a_due_date_in_the_past_is_sent_back_to_the_model() -> None:
    gemini, generate = proposer(
        side_effect=[
            response(("add_task", {"title": "Send proposal", "due_on": "2021-01-01"})),
            response(("add_task", {"title": "Send proposal", "due_on": "2027-01-01"})),
        ]
    )
    result = await gemini.understand("…", CONTEXT)
    assert result.proposals == (AddTask(title="Send proposal", due_on=date(2027, 1, 1)),)
    assert tool_results(generate) == [{"refused": "That due date has already passed."}]
