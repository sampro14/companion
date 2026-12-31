import pytest

from companion.assistant.rules import RuleProposer
from evals.cases import CONTEXT, NEEDS_A_QUESTION, UNDERSTOOD


@pytest.mark.parametrize(("text", "expected"), UNDERSTOOD)
async def test_understands(text: str, expected: object) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposal == expected


@pytest.mark.parametrize("text", NEEDS_A_QUESTION)
async def test_asks_instead_of_guessing(text: str) -> None:
    result = await RuleProposer().understand(text, CONTEXT)
    assert result.proposal is None
    assert result.reply
