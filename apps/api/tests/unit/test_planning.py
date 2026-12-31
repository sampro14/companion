from datetime import date, timedelta

import pytest

from companion.actions.payloads import (
    AddTask,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    SetReminder,
)
from companion.assistant.planning import MAX_PROPOSALS, Plan
from evals.cases import CONTEXT, RAVI, REVIEW, at

HALF_HOUR = timedelta(minutes=30)
TOMORROW = date(2026, 12, 31)  # Design review, 15:00 to 16:00.


def tomorrow(hour: int, minute: int = 0) -> ProposeCreateEvent:
    return ProposeCreateEvent(title="Call", starts_at=at(31, hour, minute, month=12, year=2026))


def test_a_clash_is_refused_with_the_nearest_free_times() -> None:
    plan = Plan(CONTEXT)
    refusal = plan.add(tomorrow(15, 30))
    assert refusal is not None
    assert [f"{t:%H:%M}" for t in refusal.free_times] == ["16:00", "14:30", "16:30"]
    assert plan.proposals == []


@pytest.mark.parametrize("start", [tomorrow(14, 30), tomorrow(16)])
def test_back_to_back_is_not_a_clash(start: Proposal) -> None:
    assert Plan(CONTEXT).add(start) is None


def test_a_clash_the_user_accepts_is_allowed() -> None:
    assert Plan(CONTEXT).add(tomorrow(15).model_copy(update={"allow_clash": True})) is None


def test_proposals_in_one_request_cannot_clash_with_each_other() -> None:
    plan = Plan(CONTEXT)
    assert plan.add(tomorrow(10)) is None
    assert plan.add(tomorrow(10, 15)) is not None


def test_moving_an_event_frees_its_old_time() -> None:
    plan = Plan(CONTEXT)
    move = ProposeMoveEvent(event_id=REVIEW.id, new_starts_at=at(4, 15))
    assert plan.add(move) is None
    assert plan.add(tomorrow(15)) is None


def test_an_event_does_not_clash_with_itself() -> None:
    move = ProposeMoveEvent(event_id=REVIEW.id, new_starts_at=at(31, 15, 30, month=12, year=2026))
    assert Plan(CONTEXT).add(move) is None


@pytest.mark.parametrize(
    "proposal",
    [
        SetReminder(title="Late", remind_at=at(30, 9, month=12, year=2026)),
        ProposeCreateEvent(title="Too far", starts_at=at(1, 9, year=2029)),
        ProposeMoveEvent(event_id=RAVI.id, new_starts_at=RAVI.starts_at),
        ProposeMoveEvent(event_id=RAVI.id.__class__(int=1), new_starts_at=at(4, 9)),
    ],
    ids=["past", "too-far", "same-time", "unknown-event"],
)
def test_rules_are_enforced(proposal: Proposal) -> None:
    assert Plan(CONTEXT).add(proposal) is not None


def test_free_times_skip_events_and_the_past() -> None:
    plan = Plan(CONTEXT)
    tomorrows = [f"{t:%H:%M}" for t in plan.free_times(TOMORROW, timedelta(hours=2))]
    assert tomorrows[0] == "09:00"
    assert "13:30" not in tomorrows  # would run into the review
    assert tomorrows[-1] == "17:00"
    # It is 10:00 today, so a time must be later than that.
    assert f"{plan.free_times(date(2026, 12, 30), HALF_HOUR)[0]:%H:%M}" == "10:30"


def test_repeats_are_ignored_and_the_number_is_limited() -> None:
    plan = Plan(CONTEXT)
    for _ in range(2):
        assert plan.add(AddTask(title="Same")) is None
    for i in range(MAX_PROPOSALS - 1):
        assert plan.add(AddTask(title=str(i))) is None
    assert plan.add(AddTask(title="One too many")) is not None
    assert len(plan.proposals) == MAX_PROPOSALS
