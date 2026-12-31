"""A deterministic proposer. It runs the demo and the tests without a model or an API key.

It covers common phrasings only. GeminiProposer is the one meant for open-ended language.
"""

import re
from datetime import datetime, time

from companion.actions.payloads import (
    AddTask,
    DraftMessage,
    Proposal,
    ProposeCreateEvent,
    ProposeMoveEvent,
    SetReminder,
)
from companion.assistant.dates import When, find_when
from companion.assistant.proposer import PROPOSAL_REPLY, Context, EventRef, Understanding

HELP = (
    "I can add a task, set a reminder, create or move an event, or draft a message. "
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


class RuleProposer:
    name = "rules"

    async def understand(self, text: str, context: Context) -> Understanding:
        text = " ".join(text.split())
        # Drafts first: their body can contain any of the other keywords.
        if match := _DRAFT.search(text):
            return _offer(
                DraftMessage(
                    recipient=match["to"] or match["to_hi"],
                    body=match["body"] or match["body_hi"],
                )
            )
        when = find_when(text, context.local_now)
        if _MOVE.search(text):
            return _move(when, context)
        if _REMIND.search(text):
            return _remind(when, context)
        if _EVENT.search(text) and when.at:
            if when.day is None:
                return Understanding(reply="Which day should I put that on?")
            return _offer(
                ProposeCreateEvent(
                    title=_title(_EVENT_VERB.sub("", when.rest)) or "Meeting",
                    starts_at=datetime.combine(when.day, when.at, context.zone),
                )
            )
        if _TASK.search(text):
            title = _title(_TASK_LEAD.sub("", when.rest))
            if not title:
                return Understanding(reply="What should the task say?")
            person = _PERSON.search(when.rest)
            return _offer(
                AddTask(
                    title=title,
                    person=(person[1] or person[2]) if person else None,
                    due_on=when.day,
                )
            )
        return Understanding(reply=HELP)


def _offer(proposal: Proposal) -> Understanding:
    return Understanding(reply=PROPOSAL_REPLY, proposal=proposal)


def _title(text: str) -> str:
    text = text.strip(" .,:;-")[:200]
    return text[:1].upper() + text[1:]


def _remind(when: When, context: Context) -> Understanding:
    title = _title(_REMIND.sub(" ", when.rest).strip())
    if not title:
        return Understanding(reply="What should I remind you about?")
    if when.day is None and when.at is None:
        return Understanding(reply="When should I remind you?")
    day = when.day or context.local_now.date()
    at = when.at or DEFAULT_REMINDER_TIME
    return _offer(SetReminder(title=title, remind_at=datetime.combine(day, at, context.zone)))


def _move(when: When, context: Context) -> Understanding:
    event = _match_event(when.rest, context.events)
    if event is None:
        return Understanding(reply="Which event do you mean? Use a name from your calendar.")
    if when.day is None and when.at is None:
        return Understanding(reply=f"When should I move “{event.title}” to?")
    current = event.starts_at.astimezone(context.zone)
    target = datetime.combine(when.day or current.date(), when.at or current.time(), context.zone)
    return _offer(ProposeMoveEvent(event_id=event.id, new_starts_at=target))


def _match_event(text: str, events: tuple[EventRef, ...]) -> EventRef | None:
    """Pick the event sharing the most words with the text; a tie counts as no match."""

    def words(value: str) -> set[str]:
        return set(re.findall(r"\w+", value.lower())) - _FILLER

    wanted = words(text)
    scored = sorted(((len(wanted & words(e.title)), e) for e in events), key=lambda s: -s[0])
    if not scored or scored[0][0] == 0:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]
