"""
models/task.py
--------------
Data-access functions for the tasks and inbox tables.
All database interaction for tasks lives here — keeping it separate
from business logic makes the code easier to test and modify.
"""

import logging
import os
from datetime import datetime
from typing import Optional, List
from database import get_connection

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Task CRUD
# ---------------------------------------------------------------------------

def create_task(
    user_id: str,
    title: str,
    due_at: Optional[datetime],
    recurrence: Optional[str] = None,
) -> int:
    """
    Insert a new task and return its ID.

    Args:
        user_id: Slack user ID
        title:   Task description
        due_at:  Due datetime (UTC, timezone-aware) or None
        recurrence: Optional recurrence rule, e.g. "weekly:wednesday"
    """
    due_str = due_at.isoformat() if due_at else None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO tasks (user_id, title, due_at, recurrence) VALUES (?, ?, ?, ?)",
        (user_id, title, due_str, recurrence),
    )
    conn.commit()
    task_id = cursor.lastrowid
    conn.close()
    logger.info(
        f"Created task #{task_id} for user {user_id}: "
        f"'{title}' due {due_str} recurrence {recurrence}"
    )
    return task_id


def get_task(task_id: int) -> Optional[dict]:
    """Fetch a single task by ID. Returns None if not found."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_tasks_for_user(user_id: str, status: str = "pending") -> List[dict]:
    """Return all tasks for a user with the given status."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM tasks WHERE user_id = ? AND status = ? ORDER BY due_at ASC NULLS LAST",
        (user_id, status),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_tasks_due_today(user_id: str) -> List[dict]:
    """Return pending tasks due today (UTC date)."""
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM tasks
        WHERE user_id = ?
          AND status = 'pending'
          AND due_at LIKE ?
        ORDER BY due_at ASC
        """,
        (user_id, f"{today}%"),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_upcoming_tasks(user_id: str, days: int = 7) -> List[dict]:
    """Return pending tasks due within the next N days."""
    now = datetime.utcnow()
    limit = now.replace(hour=23, minute=59, second=59)
    from datetime import timedelta
    limit += timedelta(days=days)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM tasks
        WHERE user_id = ?
          AND status = 'pending'
          AND due_at IS NOT NULL
          AND due_at >= ?
          AND due_at <= ?
        ORDER BY due_at ASC
        """,
        (user_id, now.isoformat(), limit.isoformat()),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_overdue_tasks(user_id: str) -> List[dict]:
    """Return pending tasks whose due time has already passed."""
    now = datetime.utcnow().isoformat()
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM tasks
        WHERE user_id = ?
          AND status = 'pending'
          AND due_at IS NOT NULL
          AND due_at < ?
        ORDER BY due_at ASC
        """,
        (user_id, now),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_task_done(task_id: int) -> bool:
    """Mark a task as done. Returns True if the task was found."""
    conn = get_connection()
    cursor = conn.execute(
        "UPDATE tasks SET status = 'done', updated_at = datetime('now') WHERE id = ?",
        (task_id,),
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated


def reschedule_task(task_id: int, new_due: datetime) -> bool:
    """Update the due date/time of a task. Returns True if found."""
    conn = get_connection()
    cursor = conn.execute(
        "UPDATE tasks SET due_at = ?, status = 'pending', updated_at = datetime('now') WHERE id = ?",
        (new_due.isoformat(), task_id),
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated


def get_all_pending_tasks_with_due() -> List[dict]:
    """
    Return ALL pending tasks that have a due date (across all users).
    Used by the scheduler to check for upcoming reminders.
    """
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM tasks WHERE status = 'pending' AND due_at IS NOT NULL"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_completed_this_week(user_id: str) -> List[dict]:
    """Return tasks completed in the last 7 days for the weekly review."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT * FROM tasks
        WHERE user_id = ?
          AND status = 'done'
          AND updated_at >= datetime('now', '-7 days')
        ORDER BY updated_at DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Inbox CRUD
# ---------------------------------------------------------------------------

def add_to_inbox(user_id: str, title: str) -> int:
    """Add a task without a due date to the Inbox. Returns the new ID."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO inbox (user_id, title) VALUES (?, ?)",
        (user_id, title),
    )
    conn.commit()
    inbox_id = cursor.lastrowid
    conn.close()
    logger.info(f"Added to inbox #{inbox_id} for {user_id}: '{title}'")
    return inbox_id


def get_inbox(user_id: str) -> List[dict]:
    """Return all inbox items for a user."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM inbox WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Reminder tracking
# ---------------------------------------------------------------------------

def reminder_was_sent(task_id: int, stage: str) -> bool:
    """Check if a specific reminder stage was already sent for a task."""
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM reminders WHERE task_id = ? AND stage = ?",
        (task_id, stage),
    ).fetchone()
    conn.close()
    return row is not None


def record_reminder_sent(task_id: int, stage: str) -> None:
    """Record that a reminder was sent so we don't send it again."""
    conn = get_connection()
    conn.execute(
        "INSERT INTO reminders (task_id, stage) VALUES (?, ?)",
        (task_id, stage),
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def get_user_timezone(user_id: str) -> str:
    """Get the user's configured timezone, defaulting to UTC."""
    conn = get_connection()
    row = conn.execute(
        "SELECT timezone FROM settings WHERE user_id = ?", (user_id,)
    ).fetchone()
    conn.close()
    return row["timezone"] if row else os.getenv("TIMEZONE", "UTC")


def get_all_user_ids() -> List[str]:
    """Return all distinct user IDs that have tasks (for scheduled broadcasts)."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT DISTINCT user_id FROM tasks UNION SELECT DISTINCT user_id FROM inbox"
    ).fetchall()
    conn.close()
    return [r["user_id"] for r in rows]
