import io
import wave
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response

from companion.core.config import Settings

from .conftest import planner


def recording(seconds: float = 1, rate: int = 16_000, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(int(seconds * rate) * 2 * channels))
    return buffer.getvalue()


class FakeTranscriber:
    def __init__(self) -> None:
        self.text = "Ravi ko Friday tak proposal bhejna hai"
        self.calls = 0

    async def transcribe(self, wav: bytes) -> str:
        self.calls += 1
        return self.text


@pytest.fixture
def transcriber(app: FastAPI) -> FakeTranscriber:
    fake = FakeTranscriber()
    app.state.transcriber = fake
    return fake


async def speak(client: AsyncClient, audio: bytes, client_id: str | None = None) -> Response:
    return await client.post(
        "/v1/messages/voice",
        data={"client_id": client_id or str(uuid4())},
        files={"audio": ("speech.wav", audio, "audio/wav")},
    )


async def test_speech_only_proposes(client: AsyncClient, transcriber: FakeTranscriber) -> None:
    body: dict[str, Any] = (await speak(client, recording())).json()
    assert body["text"] == transcriber.text
    assert body["actions"][0]["status"] == "pending"
    assert (await planner(client))["tasks"] == []


async def test_a_retry_is_not_transcribed_again(
    client: AsyncClient, transcriber: FakeTranscriber
) -> None:
    client_id = str(uuid4())
    first = await speak(client, recording(), client_id)
    second = await speak(client, recording(), client_id)
    assert first.json()["id"] == second.json()["id"]
    assert transcriber.calls == 1


async def test_silence_is_not_shown_but_counts_towards_the_limit(
    client: AsyncClient, transcriber: FakeTranscriber, settings: Settings
) -> None:
    transcriber.text = ""
    settings.messages_per_hour = 1
    body = (await speak(client, recording())).json()
    assert (body["text"], body["actions"]) == ("", [])
    assert (await client.get("/v1/messages")).json() == []
    assert (await speak(client, recording())).status_code == 429
    assert transcriber.calls == 1


@pytest.mark.parametrize(
    "audio",
    [
        b"",
        b"not audio",
        recording(rate=8_000),
        recording(channels=2),
        recording(seconds=32),
    ],
    ids=["empty", "not-audio", "wrong-rate", "stereo", "too-long"],
)
async def test_other_files_never_reach_the_model(
    client: AsyncClient, transcriber: FakeTranscriber, audio: bytes
) -> None:
    assert (await speak(client, audio)).status_code == 422
    assert transcriber.calls == 0


async def test_unavailable_without_a_model(client: AsyncClient) -> None:
    assert (await client.get("/v1/messages/voice")).json() == {"available": False}
    assert (await speak(client, recording())).status_code == 404
