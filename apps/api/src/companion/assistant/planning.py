"""Working out what fits: clashes, free times and a plan that has been checked.

This is ordinary code on purpose. Models are unreliable at comparing times, so they ask this
module instead of deciding for themselves.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

from companion.actions.payloads import (
    AddTask,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    ProposeRemember,
    SetReminder,
)
from companion.actions.policy import check_due_date, check_move, check_time
from companion.assistant.proposer import Context, EventRef, Step
from companion.core.errors import PolicyViolation

DAY_STARTS = time(9)
DAY_ENDS = time(19)
SLOT = timedelta(minutes=30)
MAX_PROPOSALS = 5


@dataclass(frozen=True)
class Refusal:
    reason: str
    # Offered when the time was the problem, nearest to the requested time first.
    free_times: tuple[datetime, ...] = ()


class Plan:
    """Collects proposals, refusing any that break a rule or clash with something."""

    def __init__(self, context: Context) -> None:
        self._context = context
        self._events = {event.id: event for event in context.events}
        self.proposals: list[Proposal] = []
        self.steps: list[Step] = []
        self.answer: str | None = None

    def add(self, proposal: Proposal) -> Refusal | None:
        """Accept a proposal, or say why not."""
        if proposal in self.proposals:
            return None
        if len(self.proposals) >= MAX_PROPOSALS:
            return Refusal(f"At most {MAX_PROPOSALS} proposals fit in one request.")
        try:
            booking = self._check(proposal)
        except PolicyViolation as violation:
            return Refusal(violation.detail)
        if booking is not None:
            clashes = self.clashes(booking)
            if clashes and not getattr(proposal, "allow_clash", False):
                return self._refuse_clash(booking, clashes)
            # Later proposals in the same request must fit around this one.
            self._events[booking.id] = booking
        self.proposals.append(proposal)
        return None

    def check_day(self, day: date, length: timedelta) -> tuple[list[EventRef], list[datetime]]:
        """The day's events in local time, and the free start times."""
        zone = self._context.zone
        events = sorted(
            (
                replace(e, starts_at=e.starts_at.astimezone(zone))
                for e in self._events.values()
                if e.starts_at.astimezone(zone).date() == day
            ),
            key=lambda e: e.starts_at,
        )
        count = f"{len(events)} event{'' if len(events) == 1 else 's'}"
        self._note(Step(f"Checked {format_day(day)}: {count}."))
        return events, self.free_times(day, length)

    def list_tasks(self) -> list[dict[str, str | None]]:
        self._note(Step("Looked through your tasks."))
        return [
            {
                "title": task.title,
                "person": task.person,
                "due": f"{format_day(task.due_on)} {task.due_on.year}" if task.due_on else None,
            }
            for task in self._context.tasks
        ]

    def answer_from_memory(self, fact_ids: list[uuid.UUID], answer: str) -> Refusal | None:
        """Accept an answer only if it names saved facts, and say when they were saved."""
        known = {fact.id: fact for fact in self._context.facts}
        facts = [known[i] for i in dict.fromkeys(fact_ids) if i in known]
        if not facts or len(facts) < len(set(fact_ids)):
            return Refusal("That isn't in memory.")
        for fact in facts:
            self._note(Step(f"From your memory: “{fact.text}”"))
        newest = max(facts, key=lambda f: f.edited_at or f.saved_at)
        source = "You changed this" if newest.edited_at else "You told me"
        when = self._how_long_ago(newest.edited_at or newest.saved_at)
        answer = answer.strip()
        stop = "" if answer.endswith((".", "!", "?", "।")) else "."
        self.answer = f"{answer}{stop} {source} {when}."
        return None

    def _how_long_ago(self, at: datetime) -> str:
        day = at.astimezone(self._context.zone).date()
        days = (self._context.local_now.date() - day).days
        return {0: "today", 1: "yesterday"}.get(days, f"on {format_day(day)}")

    def _note(self, step: Step) -> None:
        if step not in self.steps:
            self.steps.append(step)

    def clashes(self, booking: EventRef) -> list[EventRef]:
        return [
            event
            for event in self._events.values()
            if event.id != booking.id
            and event.starts_at < booking.ends_at
            and booking.starts_at < event.ends_at
        ]

    def free_times(
        self,
        day: date,
        length: timedelta,
        *,
        near: datetime | None = None,
        moving: uuid.UUID | None = None,
    ) -> list[datetime]:
        """Start times during the working day that clash with nothing."""
        zone = self._context.zone
        start = datetime.combine(day, DAY_STARTS, zone)
        latest = datetime.combine(day, DAY_ENDS, zone) - length
        found = []
        while start <= latest:
            slot = EventRef(moving or uuid.uuid4(), "", start, start + length)
            if start > self._context.now and not self.clashes(slot):
                found.append(start)
            start += SLOT
        if near is not None:
            found.sort(key=lambda t: abs(t - near))
        return found

    def _check(self, proposal: Proposal) -> EventRef | None:
        """Raise PolicyViolation, or return the calendar slot the proposal would take."""
        now = self._context.now
        if isinstance(proposal, AddTask):
            if proposal.due_on:
                check_due_date(proposal.due_on, self._context.local_now.date())
        elif isinstance(proposal, SetReminder):
            check_time(proposal.remind_at, now)
        elif isinstance(proposal, ProposeCreateEvent):
            check_time(proposal.starts_at, now)
            ends_at = proposal.starts_at + timedelta(minutes=proposal.duration_minutes)
            return EventRef(uuid.uuid4(), proposal.title, proposal.starts_at, ends_at)
        elif isinstance(proposal, ProposeMoveEvent):
            event = self._events.get(proposal.event_id)
            if event is None:
                raise PolicyViolation("I couldn't find that event on your calendar.")
            check_move(event.title, event.starts_at, proposal.new_starts_at)
            check_time(proposal.new_starts_at, now)
            ends_at = proposal.new_starts_at + (event.ends_at - event.starts_at)
            return EventRef(event.id, event.title, proposal.new_starts_at, ends_at)
        elif isinstance(proposal, ProposeRemember):
            known = {fact.id for fact in self._context.facts}
            if proposal.replaces and proposal.replaces not in known:
                raise PolicyViolation("I couldn't find the saved fact to correct.")
            if any(f.text.casefold() == proposal.text.casefold() for f in self._context.facts):
                raise PolicyViolation("I already remember that.")
        return None

    def _refuse_clash(self, booking: EventRef, clashes: list[EventRef]) -> Refusal:
        starts_at = booking.starts_at.astimezone(self._context.zone)
        names = " and ".join(f"“{event.title}”" for event in clashes)
        reason = f"{format_time(starts_at)} on {format_day(starts_at)} clashes with {names}."
        self._note(Step(reason, important=True))
        length = booking.ends_at - booking.starts_at
        free = self.free_times(starts_at.date(), length, near=starts_at, moving=booking.id)
        return Refusal(reason, tuple(free[:3]))


def format_day(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B}"


def format_time(at: datetime) -> str:
    return f"{at.hour % 12 or 12}:{at:%M} {'am' if at.hour < 12 else 'pm'}"
