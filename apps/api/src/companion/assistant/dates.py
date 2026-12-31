"""Find dates and times in short English and Hinglish sentences."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

WEEKDAYS = {
    "monday": 0, "somvaar": 0, "somwar": 0,
    "tuesday": 1, "mangalvaar": 1, "mangalwar": 1,
    "wednesday": 2, "budhvaar": 2, "budhwar": 2,
    "thursday": 3, "guruvaar": 3, "guruwar": 3,
    "friday": 4, "shukravaar": 4, "shukrawar": 4,
    "saturday": 5, "shanivaar": 5, "shaniwar": 5,
    "sunday": 6, "ravivaar": 6, "raviwar": 6, "itvaar": 6,
}  # fmt: skip
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

_BEFORE = r"(?:\b(?:by|on|before|for|this|next|coming)\s+)*"
_AFTER = r"(?:\s+(?:tak|ko|se\s+pehle)\b)?"
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"

_RELATIVE = re.compile(
    rf"{_BEFORE}\b(day after tomorrow|tomorrow|today|tonight|aaj|kal|parso)\b{_AFTER}", re.I
)
_WEEKDAY = re.compile(rf"{_BEFORE}\b({'|'.join(WEEKDAYS)})\b{_AFTER}", re.I)
_DAY_MONTH = re.compile(rf"{_BEFORE}\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH}\b{_AFTER}", re.I)
_MONTH_DAY = re.compile(rf"{_BEFORE}\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b{_AFTER}", re.I)

_PART = r"(morning|subah|afternoon|dopahar|evening|shaam|sham|night|raat)"
_CLOCK = re.compile(
    r"(?:\bat\s+)?\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|baje)\b(?:\s+(?:ko|tak))?"
    r"|\bat\s+(\d{1,2})(?::(\d{2}))?\b"
    r"|\b(\d{1,2}):(\d{2})\b",
    re.I,
)
_DAY_PART = re.compile(rf"(?:\b(?:in the|this|at)\s+)?\b{_PART}\b(?:\s+(?:ko|mein|me))?", re.I)
_PM_PARTS = {"afternoon", "dopahar", "evening", "shaam", "sham", "night", "raat"}


@dataclass(frozen=True)
class When:
    """What was found, plus the sentence with those words removed."""

    day: date | None
    at: time | None
    rest: str


def find_when(text: str, now: datetime) -> When:
    rest = text
    at, rest = _find_time(rest)
    day, rest = _find_day(rest, now.date())
    return When(day=day, at=at, rest=" ".join(rest.split()))


def _cut(text: str, match: re.Match[str]) -> str:
    return f"{text[: match.start()]} {text[match.end() :]}"


def _find_day(text: str, today: date) -> tuple[date | None, str]:
    if match := _RELATIVE.search(text):
        word = match[1].lower()
        ahead = {"tomorrow": 1, "kal": 1, "day after tomorrow": 2, "parso": 2}.get(word, 0)
        return today + timedelta(days=ahead), _cut(text, match)
    if match := _WEEKDAY.search(text):
        # A weekday always means the next one, so "Friday" said on a Friday is a week away.
        ahead = (WEEKDAYS[match[1].lower()] - today.weekday() - 1) % 7 + 1
        return today + timedelta(days=ahead), _cut(text, match)
    for pattern, day_group, month_group in ((_DAY_MONTH, 1, 2), (_MONTH_DAY, 2, 1)):
        if match := pattern.search(text):
            month = MONTHS.index(match[month_group].lower()) + 1
            for year in (today.year, today.year + 1):
                try:
                    day = date(year, month, int(match[day_group]))
                except ValueError:
                    continue
                if day >= today:
                    return day, _cut(text, match)
    return None, text


def _find_time(text: str) -> tuple[time | None, str]:
    match = _CLOCK.search(text)
    if match is None:
        return None, text
    hour = int(match[1] or match[4] or match[6])
    minute = int(match[2] or match[5] or match[7] or 0)
    if hour > 23 or minute > 59:
        return None, text
    marker = (match[3] or "").lower()
    rest = _cut(text, match)

    part = _DAY_PART.search(rest)
    part_word = part[1].lower() if part else ""
    if part:
        rest = _cut(rest, part)

    if marker == "am" or part_word in {"morning", "subah"}:
        hour = hour % 12 if hour <= 12 else hour
    elif marker == "pm" or part_word in _PM_PARTS:
        hour = hour % 12 + 12 if hour <= 12 else hour
    elif 1 <= hour <= 7 and match[6] is None:
        # "4 baje" and "at 4" mean the afternoon during a working day; "04:00" does not.
        hour += 12
    return time(hour, minute), rest
