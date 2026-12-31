from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from google import genai
from google.genai import types

from companion.actions.payloads import AddTask
from companion.assistant.gemini import GeminiProposer
from companion.assistant.proposer import Context
from companion.core.errors import ModelUnavailable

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

    assert result.proposal == AddTask(title="Send proposal", due_on=date(2027, 1, 1))
    config = generate.call_args.kwargs["config"]
    assert "2026-12-30T10:00+05:30" in config.system_instruction
    names = {d.name for d in config.tools[0].function_declarations}
    assert names == {"add_task", "create_event", "move_event", "set_reminder", "draft_message"}


@pytest.mark.parametrize(
    "call",
    [
        ("delete_everything", {}),
        ("add_task", {"title": ""}),
        ("add_task", {"title": "ok", "approved": True}),
        ("create_event", {"title": "No offset", "starts_at": "2027-01-01T10:00:00"}),
    ],
)
async def test_invalid_calls_are_dropped(call: tuple[str, dict[str, Any]]) -> None:
    gemini, _ = proposer(return_value=response(call))
    assert (await gemini.understand("…", CONTEXT)).proposal is None


async def test_plain_text_is_only_a_reply() -> None:
    gemini, _ = proposer(return_value=response(text="Which day?"))
    result = await gemini.understand("…", CONTEXT)
    assert (result.reply, result.proposal) == ("Which day?", None)


async def test_network_failure_is_reported_as_unavailable() -> None:
    # A real client and a closed port, so this fails if the SDK changes its HTTP library.
    client = genai.Client(
        api_key="unused", http_options=types.HttpOptions(base_url="http://127.0.0.1:9")
    )
    with pytest.raises(ModelUnavailable) as raised:
        await GeminiProposer(client, "test-model", 10).understand("…", CONTEXT)
    assert not isinstance(raised.value.__cause__, TimeoutError)
