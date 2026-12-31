"""Score the configured proposer on requests with known answers: `make eval`.

Wording can differ between models, so titles and message text are printed for a person to
judge, while the action, dates, times and event are compared exactly.
"""

import argparse
import asyncio
import sys
from collections import Counter

from companion.actions.payloads import Proposal
from companion.assistant.proposer import Proposer, Understanding
from companion.core.config import get_settings
from companion.core.errors import ModelUnavailable
from companion.main import build_client, build_proposer
from evals.cases import CONTEXT, HARDER, NEEDS_A_QUESTION, UNDERSTOOD

WORDING = {"title", "body", "person"}


def is_correct(result: Understanding, expected: Proposal | str | None) -> bool:
    if isinstance(expected, str):
        return result.proposal is None and expected.lower() in result.reply.lower()
    return facts(result.proposal) == facts(expected)


def facts(proposal: Proposal | None) -> dict[str, object] | None:
    return proposal.model_dump(exclude=WORDING) if proposal else None


async def main(per_minute: float, harder: bool) -> int:
    settings = get_settings()
    proposer: Proposer = build_proposer(settings, build_client(settings))
    cases: list[tuple[str, Proposal | str | None]] = (
        HARDER if harder else [*UNDERSTOOD, *((text, None) for text in NEEDS_A_QUESTION)]
    )

    async def check(position: int, text: str, expected: Proposal | str | None) -> str:
        # Even spacing keeps within the per-minute limits of free model tiers.
        await asyncio.sleep(position * 60 / per_minute)
        try:
            result = await proposer.understand(text, CONTEXT)
        except ModelUnavailable as error:
            print(f"NO ANSWER {text}\n          {str(error.__cause__ or error)[:120]}")
            return "unanswered"
        outcome = "correct" if is_correct(result, expected) else "wrong"
        print(f"{outcome.upper():9} {text}\n          {result.proposal or result.reply}")
        return outcome

    outcomes = Counter(await asyncio.gather(*(check(i, *case) for i, case in enumerate(cases))))
    answered = len(cases) - outcomes["unanswered"]
    print(f"\n{proposer.name}: {outcomes['correct']} of {answered} answered requests correct")
    if outcomes["unanswered"]:
        print(f"{outcomes['unanswered']} got no answer from the model and are not scored")
    return 0 if outcomes["correct"] == len(cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-minute", type=float, default=6000, help="requests per minute")
    parser.add_argument("--harder", action="store_true", help="use the set meant for models")
    options = parser.parse_args()
    sys.exit(asyncio.run(main(options.per_minute, options.harder)))
