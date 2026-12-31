"""Speech to text. The words then take the same path as typed ones, with the same checks."""

import contextlib
import io
import json
import wave
from typing import Protocol

from google import genai
from google.genai import types

from companion.assistant.gemini import generate
from companion.core.errors import InvalidAudio, ModelUnavailable

SAMPLE_RATE = 16_000
MAX_SECONDS = 31
MAX_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 1024

PROMPT = """Write down exactly what is said in this recording. Use Latin letters, including for \
Hindi words. Do not translate, answer or add anything. If nobody speaks, return an empty string."""


class Transcriber(Protocol):
    async def transcribe(self, wav: bytes) -> str:
        """Return the words spoken, or an empty string if there were none."""
        ...


def check_recording(data: bytes) -> None:
    """Accept only what our own recorder produces, so nothing else reaches the model."""
    try:
        with wave.open(io.BytesIO(data)) as recording:
            shape = (recording.getnchannels(), recording.getsampwidth(), recording.getframerate())
            seconds = recording.getnframes() / SAMPLE_RATE
    except (wave.Error, EOFError) as error:
        raise InvalidAudio("That recording can't be read.") from error
    if shape != (1, 2, SAMPLE_RATE):
        raise InvalidAudio("Recordings must be 16 kHz, 16-bit, mono WAV.")
    if len(data) > MAX_BYTES or seconds > MAX_SECONDS:
        raise InvalidAudio("That recording is too long. Keep it under 30 seconds.")


class GeminiTranscriber:
    def __init__(
        self, client: genai.Client, models: tuple[str, ...], timeout_seconds: float
    ) -> None:
        self._client = client
        self._models = models
        self._timeout = timeout_seconds

    async def transcribe(self, wav: bytes) -> str:
        """Try each model in turn, and fail only if none of them answers."""
        *first_choices, last = self._models
        for model in first_choices:
            with contextlib.suppress(ModelUnavailable):
                return await self._ask(model, wav)
        return await self._ask(last, wav)

    async def _ask(self, model: str, wav: bytes) -> str:
        response = await generate(
            self._client,
            model,
            self._timeout,
            contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), PROMPT],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema={
                    "type": "object",
                    "properties": {"transcript": {"type": "string"}},
                    "required": ["transcript"],
                },
            ),
        )
        try:
            transcript = json.loads(response.text or "")["transcript"]
        except (ValueError, KeyError, TypeError) as error:
            raise ModelUnavailable("I couldn't make that out. Please try again.") from error
        return str(transcript).strip()[:1000]
