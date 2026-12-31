"""A deterministic proposer. It runs the demo and the tests without a model or an API key.

It covers common phrasings only. GeminiProposer is the one meant for open-ended language.
"""

import re
from datetime import date, datetime, time, timedelta

from companion.actions.payloads import (
    AddTask,
    DraftMessage,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    ProposeRemember,
    SetReminder,
)
from companion.assistant.dates import When, find_when
from companion.assistant.planning import Plan, format_day, format_time
from companion.assistant.proposer import PROPOSAL_REPLY, Context, EventRef, FactRef, Understanding

HELP = (
    "I can add a task, set a reminder, create or move an event, draft a message, "
    "or remember a fact. "
    "Try “Ravi ko Friday tak proposal bhejna hai”."
)
DEFAULT_REMINDER_TIME = time(9, 0)

_MOVE = re.compile(r"\b(move|shift|reschedule|postpone)\b", re.I)
_REMIND = re.compile(
    r"\b(?:please\s+)?remind\s+me(?:\s+(?:to|about|that))?\b"
    r"|\b(?:mujhe\s+)?yaad\s+(?:dila\w*|kara\w*)(?:\s+(?:dena|do))?\b"
    r"|\bset\s+a\s+reminder(?:\s+(?:to|for|about))?\b",
    re.I,
)
_DRAFT = re.compile(
    r"\b(?:draft|write)\s+(?:a\s+)?(?:message|msg|note|email)\s+(?:to|for)\s+(?P<to>[\w.]+)"
    r"(?:\s+(?:saying|that|about)\b|\s*[:,-])\s*(?P<body>.+)"
    r"|\b(?P<to_hi>[\w.]+)\s+ko\s+(?:message|msg)\s+likh\w*(?:\s+ki\b|\s*[:,-])\s*(?P<body_hi>.+)",
    re.I | re.S,
)
_EVENT = re.compile(r"\b(meeting|meet|call|appointment|interview|milna|schedule|book)\b", re.I)
# Clearly asks for a calendar entry, so a day alone is enough to look for a free time.
_BOOKING = re.compile(r"\b(?:schedule|book|set\s+up|rakho|rakh\s+do)\b", re.I)
_ASK_DAY = re.compile(
    r"\bwhat(?:'|’)?s\s+(?:on|in)\b|\bwhat\s+(?:is\s+on|do\s+i\s+have)\b"
    r"|\bkya\s+(?:kya\s+)?(?:hai|h)\b",
    re.I,
)
_REMEMBER = re.compile(
    r"^(?:please\s+)?(?:yaad\s+rakh\w*|remember(?!\s+to\b)(?:\s+that)?|note\s+(?:that|kar\s+lo))"
    r"\b[\s,:]*(?:ki\s+)?(?P<fact>.+)$",
    re.I,
)
_QUESTION = re.compile(r"\?$|\b(?:kitn\w+|kya|kab|kahan|kaun|what|when|where|who|how)\b", re.I)
_ASKS = re.compile(r"\?$|\bkitn\w+", re.I)
_AND = re.compile(r"[,;]?\s+(?:aur|and(?:\s+(?:then|also))?)\s+|\s*;\s*", re.I)
_EVENT_VERB = re.compile(
    r"^(?:please\s+)?(?:schedule|book|set\s+up|create|add)\s+(?:an?\s+)?|\s+(?:rakho|rakh\s+do|hai)$",
    re.I,
)
_TASK = re.compile(
    r"\w(?:na|ni|ne)\s+(?:hai|hain|h)\b|\b(?:need|have)\s+to\b|\bmust\b|\btodo\b|\btask\b"
    r"|\bi(?:'|’)?ll\b|\bi\s+will\b|\bpromised\b",
    re.I,
)
_TASK_LEAD = re.compile(
    r"^(?:add\s+(?:a\s+)?task(?:\s+to)?|todo|i\s+(?:need|have)\s+to|i\s+must|i(?:'|’)ll|i\s+will)\b"
    r"\s*:?\s*",
    re.I,
)
_PERSON = re.compile(r"\b([A-Z][a-z]+)\s+ko\b|\b(?:to|with|for)\s+([A-Z][a-z]+)\b")
_FILLER = {"the", "with", "my", "a", "an", "to", "and", "event"}
_COMMON = _FILLER | set(
    [
        "is",
        "was",
        "are",
        "does",
        "do",
        "did",
        "of",
        "for",
        "what",
        "when",
        "where",
        "who",
        "how",
        "much",
        "many",
        "ka",
        "ki",
        "ke",
        "ko",
        "hai",
        "h",
        "tha",
        "thi",
        "kya",
        "kab",
        "kahan",
        "kaun",
        "kitna",
        "kitni",
        "kitne",
        "se",
        "mein",
    ]
)


class RuleProposer:
    name = "rules"

    async def understand(self, text: str, context: Context) -> Understanding:
        text = " ".join(text.split())
        plan = Plan(context)
        whole = _parse(text, context, plan)
        if not _DRAFT.search(text):
            parts = [_parse(part, context, plan) for part in _AND.split(text)]
            # Split only if every part stands alone: "a call with Ravi and Neha" is one event.
            proposals = [part for part in parts if not isinstance(part, str)]
            if len(parts) > 1 and len(proposals) == len(parts):
                return _offer(plan, proposals)
        if isinstance(whole, str):
            return Understanding(reply=whole, steps=tuple(plan.steps))
        return _offer(plan, [whole])


def _parse(text: str, context: Context, plan: Plan) -> Proposal | str:
    """One proposal, or a question to ask."""
    # Drafts first: their body can contain any of the other keywords.
    if match := _DRAFT.search(text):
        return DraftMessage(
            recipient=match["to"] or match["to_hi"], body=match["body"] or match["body_hi"]
        )
    when = find_when(text, context.local_now)
    if match := _REMEMBER.search(text):
        return ProposeRemember(text=_title(match["fact"]))
    if when.day and _ASK_DAY.search(text):
        return _events_on(when.day, plan)
    if _MOVE.search(text):
        return _move(when, context)
    if _REMIND.search(text):
        return _remind(when, context)
    if _EVENT.search(text) and (when.at or _BOOKING.search(text)):
        if when.day is None:
            return "Which day should I put that on?"
        if when.at:
            starts_at = datetime.combine(when.day, when.at, context.zone)
        else:
            free = plan.free_times(when.day, timedelta(minutes=30))
            if not free:
                return "That day has no free time left. Which other day would work?"
            starts_at = free[0]
        return ProposeCreateEvent(
            title=_title(_EVENT_VERB.sub("", when.rest)) or "Meeting", starts_at=starts_at
        )
    if _QUESTION.search(text) and (fact := _match_fact(text, context.facts)):
        plan.answer_from_memory([fact.id], f"{fact.text.rstrip('.')}.")
        return plan.answer or HELP
    # "kitna hai" (how much is it) looks like "karna hai" (have to do).
    if _TASK.search(text) and not _ASKS.search(text):
        title = _title(_TASK_LEAD.sub("", when.rest))
        if not title:
            return "What should the task say?"
        person = _PERSON.search(when.rest)
        return AddTask(
            title=title,
            person=(person[1] or person[2]) if person else None,
            due_on=when.day,
        )
    return HELP


def _events_on(day: date, plan: Plan) -> str:
    events, _ = plan.check_day(day, timedelta(minutes=30))
    if not events:
        return f"Nothing on {format_day(day)}."
    listed = ", ".join(f"{event.title} at {format_time(event.starts_at)}" for event in events)
    return f"On {format_day(day)}: {listed}."


def _offer(plan: Plan, proposals: list[Proposal]) -> Understanding:
    """Check each proposal, moving one that clashes to the nearest free time that day."""
    problems = []
    for proposal in proposals:
        refusal = plan.add(proposal)
        if refusal and refusal.free_times:
            refusal = plan.add(_at(proposal, refusal.free_times[0]))
        if refusal:
            problems.append(refusal.reason)
    reply = " ".join(([PROPOSAL_REPLY] if plan.proposals else []) + problems)
    return Understanding(reply=reply, proposals=tuple(plan.proposals), steps=tuple(plan.steps))


def _at(proposal: Proposal, when: datetime) -> Proposal:
    field = "new_starts_at" if isinstance(proposal, ProposeMoveEvent) else "starts_at"
    return proposal.model_copy(update={field: when})


def _title(text: str) -> str:
    text = text.strip(" .,:;-")[:200]
    return text[:1].upper() + text[1:]


def _remind(when: When, context: Context) -> Proposal | str:
    title = _title(_REMIND.sub(" ", when.rest).strip())
    if not title:
        return "What should I remind you about?"
    if when.day is None and when.at is None:
        return "When should I remind you?"
    day = when.day or context.local_now.date()
    at = when.at or DEFAULT_REMINDER_TIME
    return SetReminder(title=title, remind_at=datetime.combine(day, at, context.zone))


def _move(when: When, context: Context) -> Proposal | str:
    event = _match_event(when.rest, context.events)
    if event is None:
        return "Which event do you mean? Use a name from your calendar."
    if when.day is None and when.at is None:
        return f"When should I move “{event.title}” to?"
    current = event.starts_at.astimezone(context.zone)
    target = datetime.combine(when.day or current.date(), when.at or current.time(), context.zone)
    return ProposeMoveEvent(event_id=event.id, new_starts_at=target)


def _match_event(text: str, events: tuple[EventRef, ...]) -> EventRef | None:
    return _closest(text, [(event.title, event) for event in events], _FILLER)


def _match_fact(text: str, facts: tuple[FactRef, ...]) -> FactRef | None:
    # One shared word, such as a name, could be a fact about something else.
    return _closest(text, [(fact.text, fact) for fact in facts], _COMMON, at_least=2)


def _closest[T](
    text: str, options: list[tuple[str, T]], ignore: set[str], at_least: int = 1
) -> T | None:
    """Pick the option sharing the most words with the text; a tie counts as no match."""

    def words(value: str) -> set[str]:
        return set(re.findall(r"\w+", value.lower())) - ignore

    wanted = words(text)
    scored = sorted(((len(wanted & words(o)), item) for o, item in options), key=lambda s: -s[0])
    if not scored or scored[0][0] < at_least:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]
