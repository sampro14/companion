import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from google.genai import errors, types

from companion.assistant.transcriber import GeminiTranscriber
from companion.core.errors import ModelUnavailable

OVERLOADED = errors.ServerError(503, {"error": {"message": "busy"}})


def answer(text: str) -> types.GenerateContentResponse:
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


def transcriber(*results: Any) -> tuple[GeminiTranscriber, AsyncMock]:
    generate = AsyncMock(side_effect=results)
    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    return GeminiTranscriber(client, ("fast", "backup"), 1), generate  # type: ignore[arg-type]


async def test_uses_only_the_fast_model_when_it_answers() -> None:
    subject, generate = transcriber(answer(json.dumps({"transcript": " Ravi ko call karna hai "})))
    assert await subject.transcribe(b"wav") == "Ravi ko call karna hai"
    assert [call.kwargs["model"] for call in generate.call_args_list] == ["fast"]


@pytest.mark.parametrize("first", [OVERLOADED, answer("not json"), answer("[]")])
async def test_falls_back_when_the_fast_model_fails(first: Any) -> None:
    subject, generate = transcriber(first, answer(json.dumps({"transcript": "hello"})))
    assert await subject.transcribe(b"wav") == "hello"
    assert [call.kwargs["model"] for call in generate.call_args_list] == ["fast", "backup"]


async def test_reports_an_outage_when_both_fail() -> None:
    subject, _ = transcriber(OVERLOADED, OVERLOADED)
    with pytest.raises(ModelUnavailable):
        await subject.transcribe(b"wav")
