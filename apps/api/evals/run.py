"""Score the configured proposer on requests with known answers: `make eval`.

Wording can differ between models, so titles and message text are printed for a person to
judge, while the actions, dates, times and events are compared exactly.
"""

import argparse
import asyncio
import dataclasses
import sys
from collections import Counter
from collections.abc import Callable

from companion.actions.payloads import Proposal
from companion.assistant.proposer import Context, Proposer, Understanding
from companion.core.config import get_settings
from companion.core.errors import ModelUnavailable
from companion.main import build_client, build_proposer
from evals.cases import AGENT, CONTEXT, HARDER, MEMORY, NEEDS_A_QUESTION, UNDERSTOOD, facts

Check = Callable[[Understanding], bool]
Case = tuple[str, Check, Context]


def expect(expected: Proposal | str | None) -> Check:
    if expected is None:
        return lambda result: not result.proposals
    if isinstance(expected, str):
        return lambda result: not result.proposals and expected.lower() in result.reply.lower()
    return lambda result: [facts(p) for p in result.proposals] == [facts(expected)]


SETS: dict[str, list[Case]] = {
    "common": [
        *((text, expect(answer), CONTEXT) for text, answer in UNDERSTOOD),
        *((text, expect(None), CONTEXT) for text in NEEDS_A_QUESTION),
    ],
    "harder": [(text, expect(answer), CONTEXT) for text, answer in HARDER],
    "agent": [
        (
            case.text,
            lambda result, case=case: case.is_right(result.proposals),  # type: ignore[misc]
            dataclasses.replace(CONTEXT, history=case.history),
        )
        for case in AGENT
    ],
    "memory": MEMORY,
}


async def main(cases: list[Case], per_minute: float) -> int:
    settings = get_settings()
    proposer: Proposer = build_proposer(settings, build_client(settings))

    async def score(position: int, text: str, is_right: Check, context: Context) -> str:
        # Even spacing keeps within the per-minute limits of free model tiers.
        await asyncio.sleep(position * 60 / per_minute)
        try:
            result = await proposer.understand(text, context)
        except ModelUnavailable as error:
            print(f"NO ANSWER {text}\n          {str(error.__cause__ or error)[:120]}")
            return "unanswered"
        outcome = "correct" if is_right(result) else "wrong"
        lines = [*(f"({step.text})" for step in result.steps), *result.proposals, result.reply]
        print(f"{outcome.upper():9} {text}", *lines, sep="\n          ")
        return outcome

    outcomes = Counter(await asyncio.gather(*(score(i, *case) for i, case in enumerate(cases))))
    answered = len(cases) - outcomes["unanswered"]
    print(f"\n{proposer.name}: {outcomes['correct']} of {answered} answered requests correct")
    if outcomes["unanswered"]:
        print(f"{outcomes['unanswered']} got no answer from the model and are not scored")
    return 0 if outcomes["correct"] == len(cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-minute", type=float, default=6000, help="requests per minute")
    parser.add_argument("--set", choices=SETS, default="common")
    options = parser.parse_args()
    sys.exit(asyncio.run(main(SETS[options.set], options.per_minute)))
