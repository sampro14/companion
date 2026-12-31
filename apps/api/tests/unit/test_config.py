import pytest
from pydantic import ValidationError

from companion.core.config import Settings


@pytest.mark.parametrize("key", [None, ""])
def test_gemini_without_a_key_fails_at_startup(key: str | None) -> None:
    with pytest.raises(ValidationError, match="COMPANION_GEMINI_API_KEY"):
        Settings(_env_file=None, proposer="gemini", gemini_api_key=key)  # type: ignore[call-arg, arg-type]
