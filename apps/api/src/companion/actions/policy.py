"""Rules every action must meet, whoever proposes it."""

from datetime import datetime, timedelta

from companion.core.errors import PolicyViolation

MAX_AHEAD = timedelta(days=366)


def check_time(when: datetime, now: datetime) -> None:
    if when <= now:
        raise PolicyViolation("That time has already passed.")
    if when > now + MAX_AHEAD:
        raise PolicyViolation("That is more than a year away.")


def check_move(title: str, current: datetime, new: datetime) -> None:
    if new == current:
        raise PolicyViolation(f"“{title}” is already at that time. When should it move to?")
