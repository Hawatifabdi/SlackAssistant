"""
utils/nlp_parser.py
-------------------
A simple natural-language parser for extracting task titles and due dates
from user messages like:
  "remind me to study Rust at 7pm"
  "submit Bitcoin application tomorrow at 5pm"
  "finish portfolio next Friday at 3pm"

No external AI APIs — just regex and dateutil.
"""

import re
import logging
from datetime import datetime, timedelta
from typing import Optional, Tuple
from dateutil.relativedelta import relativedelta
from dateutil import tz

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex patterns for time expressions
# ---------------------------------------------------------------------------

# Matches: 7pm, 7:30pm, 14:00, 9:45am, 3 pm
TIME_PATTERN = re.compile(
    r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b",
    re.IGNORECASE,
)

# Matches relative day words
RELATIVE_DAY_PATTERN = re.compile(
    r"\b(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"next\s+monday|next\s+tuesday|next\s+wednesday|next\s+thursday|next\s+friday|"
    r"next\s+saturday|next\s+sunday)\b",
    re.IGNORECASE,
)

# Matches short relative offsets: in 2 min, in 15 minutes, in 1 hour
RELATIVE_OFFSET_PATTERN = re.compile(
    r"\b(?:in|after)\s+(\d{1,3})\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours)\b",
    re.IGNORECASE,
)

# "Remind me to" / "remind me" prefix to strip from task title
REMINDER_PREFIX = re.compile(
    r"^(remind\s+me\s+to|remind\s+me|remember\s+to|don't\s+let\s+me\s+forget\s+to)\s+",
    re.IGNORECASE,
)

# Day name → weekday index (Monday=0)
DAY_NAMES = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

DAY_ALIASES = {
    "mon": "monday",
    "monday": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "tuesday": "tuesday",
    "tuesdat": "tuesday",
    "wed": "wednesday",
    "weds": "wednesday",
    "wednesday": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "thursday": "thursday",
    "fri": "friday",
    "friday": "friday",
    "sat": "saturday",
    "saturday": "saturday",
    "sun": "sunday",
    "sunday": "sunday",
}

WEEKLY_RECURRENCE_PATTERN = re.compile(
    r"\bevery\s+("
    r"mon(?:day)?|tue(?:s|sday|sdat)?|wed(?:s|nesday)?|"
    r"thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?"
    r")\b",
    re.IGNORECASE,
)

RECURRENCE_DURATION_PATTERN = re.compile(
    r"\bfor\s+(?:(\d{1,2}|a|an)\s+)?"
    r"(week|weeks|month|months)\b",
    re.IGNORECASE,
)


def _next_weekday(reference: datetime, weekday: int) -> datetime:
    """Return the next occurrence of a weekday from reference date."""
    days_ahead = weekday - reference.weekday()
    if days_ahead <= 0:  # Already past this day this week
        days_ahead += 7
    return reference + timedelta(days=days_ahead)


def _parse_day(day_str: str, reference: datetime) -> Optional[datetime]:
    """Convert a day expression like 'tomorrow' or 'next Friday' to a datetime."""
    day_str = day_str.lower().strip()

    if day_str == "today":
        return reference.replace(hour=9, minute=0, second=0, microsecond=0)

    if day_str == "tomorrow":
        return (reference + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )

    # "next Monday" etc.
    if day_str.startswith("next "):
        name = day_str[5:]
        if name in DAY_NAMES:
            target = _next_weekday(reference, DAY_NAMES[name])
            return target.replace(hour=9, minute=0, second=0, microsecond=0)

    # Plain day name like "Friday" — means the upcoming occurrence
    if day_str in DAY_NAMES:
        target = _next_weekday(reference, DAY_NAMES[day_str])
        return target.replace(hour=9, minute=0, second=0, microsecond=0)

    return None


def _clean_title(title: str, original: str) -> str:
    """Remove small leftover words after date/time phrases are stripped."""
    title = re.sub(r"^(at|on|by|for|to)\s+", "", title, flags=re.IGNORECASE).strip()
    title = title.strip(" ,.-")
    return title or original


def parse_weekly_recurrence_message(
    message: str,
    user_timezone: str = "UTC",
) -> Tuple[Optional[str], Optional[datetime], Optional[str]]:
    """
    Parse weekly recurring reminders like:
      "remind me to submit report every Wednesday at 9pm"

    Returns (title, first_due_datetime_utc, recurrence_rule). If no weekly
    recurrence is found, due datetime and recurrence are None.
    """
    user_tz = tz.gettz(user_timezone) or tz.UTC
    now = datetime.now(tz=user_tz)
    original = message.strip()
    title = REMINDER_PREFIX.sub("", original).strip()

    recurrence_match = WEEKLY_RECURRENCE_PATTERN.search(title)
    if not recurrence_match:
        return (None, None, None)

    weekday_name = DAY_ALIASES[recurrence_match.group(1).lower()]
    due_date = _next_weekday(now, DAY_NAMES[weekday_name])

    duration_match = RECURRENCE_DURATION_PATTERN.search(title)
    until_date = None
    if duration_match:
        amount_text = duration_match.group(1) or "1"
        amount = 1 if amount_text.lower() in ("a", "an") else int(amount_text)
        unit = duration_match.group(2).lower()
        if unit.startswith("month"):
            until_date = (now + relativedelta(months=amount)).date().isoformat()
        else:
            until_date = (now + timedelta(weeks=amount)).date().isoformat()
        title = title[: duration_match.start()] + title[duration_match.end() :]
        recurrence_match = WEEKLY_RECURRENCE_PATTERN.search(title)
        if not recurrence_match:
            return (None, None, None)

    time_match = _parse_time(title)
    if time_match:
        hour, minute = time_match
    else:
        hour, minute = 9, 0

    due_date = due_date.replace(hour=hour, minute=minute, second=0, microsecond=0)

    title = title[: recurrence_match.start()] + title[recurrence_match.end() :]
    title = re.sub(
        r"\s*(at\s+)?\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()

    recurrence = f"weekly:{weekday_name}"
    if until_date:
        recurrence = f"{recurrence}:until:{until_date}"

    return (
        _clean_title(title, original),
        due_date.astimezone(tz.UTC),
        recurrence,
    )


def _parse_time(text: str) -> Optional[Tuple[int, int]]:
    """
    Extract (hour, minute) from a time expression.
    Returns None if no time found.
    Examples: "7pm" → (19, 0), "7:30am" → (7, 30), "14:00" → (14, 0)
    """
    match = TIME_PATTERN.search(text)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2)) if match.group(2) else 0
    meridiem = (match.group(3) or "").lower()

    # Validate hour range before applying am/pm
    if hour > 23:
        return None

    if meridiem == "pm" and hour != 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    elif not meridiem and hour <= 12:
        # Ambiguous — assume PM for hours 1-9 (more natural for task scheduling)
        if 1 <= hour <= 9:
            hour += 12

    if hour > 23 or minute > 59:
        return None

    return (hour, minute)


def parse_task_message(
    message: str,
    user_timezone: str = "UTC",
) -> Tuple[Optional[str], Optional[datetime]]:
    """
    Parse a natural-language task message.

    Returns:
        (title, due_datetime)
        - title: cleaned task description (str or None)
        - due_datetime: aware datetime in UTC (or None if no date found)

    Examples:
        "remind me to study Rust at 7pm"
          → ("study Rust", datetime(today, 19:00, UTC))

        "finish portfolio next Friday at 3pm"
          → ("finish portfolio", datetime(next Friday, 15:00, UTC))

        "learn open source"
          → ("learn open source", None)   ← goes to Inbox
    """
    user_tz = tz.gettz(user_timezone) or tz.UTC
    now = datetime.now(tz=user_tz)

    original = message.strip()

    # 1. Strip common prefixes like "remind me to"
    title = REMINDER_PREFIX.sub("", original).strip()

    # 2. Find a day expression in the message
    offset_match = RELATIVE_OFFSET_PATTERN.search(title)
    day_match = RELATIVE_DAY_PATTERN.search(title)
    due_date: Optional[datetime] = None

    if offset_match:
        amount = int(offset_match.group(1))
        unit = offset_match.group(2).lower()
        if unit.startswith("h"):
            due_date = now + timedelta(hours=amount)
        else:
            due_date = now + timedelta(minutes=amount)
        due_date = due_date.replace(second=0, microsecond=0)
        title = title[: offset_match.start()] + title[offset_match.end() :]

    elif day_match:
        due_date = _parse_day(day_match.group(0), now)
        # Remove the day phrase from the title
        title = title[: day_match.start()] + title[day_match.end() :]

    # 3. Find a time expression in the message
    time_match = None if offset_match else _parse_time(title)
    if time_match:
        hour, minute = time_match
        if due_date is None:
            # No day found — assume today
            due_date = now.replace(second=0, microsecond=0)
            # If the time is already past, assume tomorrow
            candidate = due_date.replace(hour=hour, minute=minute)
            if candidate <= now:
                due_date = (now + timedelta(days=1)).replace(second=0, microsecond=0)
            else:
                due_date = candidate
        due_date = due_date.replace(hour=hour, minute=minute, second=0, microsecond=0)

        # Remove time pattern from title (e.g. "at 7pm", "7:30pm")
        title = re.sub(
            r"\s*(at\s+)?\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", "", title, flags=re.IGNORECASE
        ).strip()

    # 4. Clean up leftover prepositions/conjunctions at start/end
    title = _clean_title(title, original)

    # 5. Convert to UTC
    if due_date is not None:
        # Make timezone-aware if not already
        if due_date.tzinfo is None:
            due_date = due_date.replace(tzinfo=user_tz)
        due_date = due_date.astimezone(tz.UTC)

    return (title, due_date)


def format_due_date(due_at: Optional[str], user_timezone: str = "UTC") -> str:
    """
    Format a UTC ISO datetime string for display in user's timezone.
    Returns "No due date" if None.
    """
    if not due_at:
        return "No due date"

    user_tz = tz.gettz(user_timezone) or tz.UTC
    dt = datetime.fromisoformat(due_at).replace(tzinfo=tz.UTC)
    local = dt.astimezone(user_tz)

    now_local = datetime.now(tz=user_tz)

    # Show "Today", "Tomorrow", or the full date
    if local.date() == now_local.date():
        prefix = "Today"
    elif local.date() == (now_local + timedelta(days=1)).date():
        prefix = "Tomorrow"
    else:
        prefix = local.strftime("%A, %b %d")  # e.g. "Friday, Jul 05"

    return f"{prefix} at {local.strftime('%I:%M %p').lstrip('0')}"  # e.g. "Today at 7:00 PM"
