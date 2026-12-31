from datetime import UTC, date

from companion.actions.payloads import AddTask, ProposeCreateEvent
from evals.cases import _exactly, at


def test_the_same_instant_in_another_time_zone_is_correct() -> None:
    expected = ProposeCreateEvent(title="Call", starts_at=at(4, 16))
    actual = ProposeCreateEvent(title="Call Ravi", starts_at=at(4, 16).astimezone(UTC))
    assert _exactly(expected)((actual,))


def test_order_does_not_matter_but_every_proposal_does() -> None:
    task = AddTask(title="Proposal", due_on=date(2027, 1, 1))
    event = ProposeCreateEvent(title="Call", starts_at=at(4, 16))
    assert _exactly(task, event)((event, task))
    assert not _exactly(task, event)((event,))
    assert not _exactly(task)((task, task))
    assert not _exactly(event)((ProposeCreateEvent(title="Call", starts_at=at(4, 17)),))
