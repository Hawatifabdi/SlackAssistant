"""
services/reminder_service.py
-----------------------------
Contains the logic for deciding WHEN to send reminder notifications.
The scheduler calls check_and_send_reminders() every minute.

Reminder stages:
  30min_before → 30 minutes before due time
  at_time      → at the exact due time (within a 1-minute window)
  15min_after  → 15 minutes past due
  1hr_after    → 1 hour past due
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from dateutil import tz

from models import (
    get_all_pending_tasks_with_due,
    reminder_was_sent,
    record_reminder_sent,
    get_user_timezone,
    get_task,
    reschedule_task,
    mark_task_done,
)
from services.formatter import reminder_blocks

logger = logging.getLogger(__name__)

# Reminder stages: (stage_name, minutes_from_due)
# Negative = before due time, positive = after due time
REMINDER_STAGES = [
    ("30min_before", -30),
    ("at_time",        0),
    ("15min_after",   15),
    ("1hr_after",     60),
]


def check_and_send_reminders(slack_client) -> None:
    """
    Called every minute by the scheduler.
    Checks all pending tasks and sends reminders at the right times.
    """
    now = datetime.now(tz=timezone.utc)
    tasks = get_all_pending_tasks_with_due()

    for task in tasks:
        try:
            _process_task_reminders(task, now, slack_client)
        except Exception as e:
            logger.error(f"Error processing reminders for task #{task['id']}: {e}")


def _process_task_reminders(task: dict, now: datetime, slack_client) -> None:
    """Check and send any due reminders for a single task."""
    due_at = datetime.fromisoformat(task["due_at"]).replace(tzinfo=timezone.utc)
    user_id = task["user_id"]
    user_tz = get_user_timezone(user_id)

    for stage, offset_minutes in REMINDER_STAGES:
        # When should this stage fire?
        trigger_time = due_at + timedelta(minutes=offset_minutes)

        # Check if we're within the 1-minute window for this stage
        # (scheduler runs every minute, so we use a ±1 min window)
        window_start = trigger_time - timedelta(seconds=30)
        window_end   = trigger_time + timedelta(seconds=90)

        if not (window_start <= now <= window_end):
            continue  # Not time yet (or already past)

        if reminder_was_sent(task["id"], stage):
            continue  # Already sent this stage

        # Send the reminder!
        _send_reminder(slack_client, task, stage, user_id, user_tz)
        record_reminder_sent(task["id"], stage)
        logger.info(f"Sent '{stage}' reminder for task #{task['id']} to {user_id}")

        if stage == "at_time" and task.get("recurrence"):
            _advance_recurring_task(task, due_at)


def _send_reminder(slack_client, task: dict, stage: str, user_id: str, user_tz: str) -> None:
    """Send a Slack DM reminder to the user."""
    blocks = reminder_blocks(task, stage, user_tz)
    slack_client.chat_postMessage(
        channel=user_id,  # DM the user directly by their user ID
        blocks=blocks,
        text=f"Reminder: {task['title']}",  # Fallback text for notifications
    )


def _advance_recurring_task(task: dict, due_at: datetime) -> None:
    """Move a recurring task to its next occurrence after the due-time alert."""
    recurrence = task.get("recurrence") or ""
    if not recurrence.startswith("weekly:"):
        return

    next_due = due_at + timedelta(days=7)
    until_date = _recurrence_until_date(recurrence)

    if until_date:
        user_tz = tz.gettz(get_user_timezone(task["user_id"])) or tz.UTC
        next_local_date = next_due.astimezone(user_tz).date().isoformat()
        if next_local_date > until_date:
            mark_task_done(task["id"])
            logger.info(
                f"Completed recurring task #{task['id']} after final occurrence "
                f"({recurrence})"
            )
            return

    reschedule_task(task["id"], next_due)

    from database import get_connection
    conn = get_connection()
    conn.execute("DELETE FROM reminders WHERE task_id = ?", (task["id"],))
    conn.commit()
    conn.close()

    logger.info(
        f"Advanced recurring task #{task['id']} to {next_due.isoformat()} "
        f"({recurrence})"
    )


def _recurrence_until_date(recurrence: str) -> Optional[str]:
    """Extract YYYY-MM-DD end date from recurrence text, if present."""
    parts = recurrence.split(":")
    if len(parts) >= 4 and parts[-2] == "until":
        return parts[-1]
    return None


# ---------------------------------------------------------------------------
# Snooze helper
# ---------------------------------------------------------------------------

def snooze_task(task_id: int, minutes: int) -> Optional[dict]:
    """
    Reschedule a task by N minutes from now.
    Returns the updated task dict, or None if not found.
    """
    task = get_task(task_id)
    if not task:
        return None

    new_due = datetime.now(tz=timezone.utc) + timedelta(minutes=minutes)
    reschedule_task(task_id, new_due)

    # Clear existing reminders so they fire again after the snooze
    from database import get_connection
    conn = get_connection()
    conn.execute("DELETE FROM reminders WHERE task_id = ?", (task_id,))
    conn.commit()
    conn.close()

    return get_task(task_id)


def move_task_to_tomorrow(task_id: int) -> Optional[dict]:
    """
    Move a task to the same time tomorrow.
    If no time is set, defaults to 9:00 AM tomorrow.
    """
    task = get_task(task_id)
    if not task:
        return None

    if task.get("due_at"):
        current_due = datetime.fromisoformat(task["due_at"]).replace(tzinfo=timezone.utc)
        new_due = current_due + timedelta(days=1)
    else:
        new_due = (datetime.now(tz=timezone.utc) + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )

    reschedule_task(task_id, new_due)

    # Clear reminder records so they fire again tomorrow
    from database import get_connection
    conn = get_connection()
    conn.execute("DELETE FROM reminders WHERE task_id = ?", (task_id,))
    conn.commit()
    conn.close()

    return get_task(task_id)
