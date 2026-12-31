"""Score the configured proposer on requests with known answers: `make eval`.

Wording can differ between models, so titles and message text are printed for a person to
judge, while the action, dates, times and event are compared exactly.
"""

import asyncio
import sys

from companion.actions.payloads import Proposal
from companion.assistant.proposer import Proposer
from companion.core.config import get_settings
from companion.core.errors import ModelUnavailable
from companion.main import build_proposer
from evals.cases import CONTEXT, NEEDS_A_QUESTION, UNDERSTOOD

WORDING = {"title", "body", "person"}
PARALLEL = 4


def facts(proposal: Proposal | None) -> dict[str, object] | None:
    return proposal.model_dump(exclude=WORDING) if proposal else None


async def main() -> int:
    proposer: Proposer = build_proposer(get_settings())
    limit = asyncio.Semaphore(PARALLEL)
    cases: list[tuple[str, Proposal | None]] = [
        *UNDERSTOOD,
        *((text, None) for text in NEEDS_A_QUESTION),
    ]

    async def check(text: str, expected: Proposal | None) -> bool:
        async with limit:
            try:
                result = await proposer.understand(text, CONTEXT)
            except ModelUnavailable as error:
                print(f"ERROR {text}\n      {error.__cause__!r}")
                return False
        passed = facts(result.proposal) == facts(expected)
        print(f"{'PASS ' if passed else 'WRONG'} {text}\n      {result.proposal or result.reply}")
        return passed

    results = await asyncio.gather(*(check(text, expected) for text, expected in cases))
    print(f"\n{proposer.name}: {sum(results)} of {len(results)} correct")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
