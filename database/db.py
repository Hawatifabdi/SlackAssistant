"""
database/db.py
--------------
Handles the SQLite database connection and schema creation.
All tables are created automatically when the app starts.
"""

import sqlite3
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """
    Create and return a SQLite connection.
    Uses row_factory so we can access columns by name (like a dict).
    """
    path = db_path or os.getenv("DATABASE_PATH", "assistant.db")
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # Access columns by name, e.g. row["title"]
    conn.execute("PRAGMA journal_mode=WAL")  # Better concurrent access
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """
    Create all tables if they don't already exist.
    Safe to call on every startup.
    """
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # ------------------------------------------------------------------
    # TASKS table
    # Stores tasks that have a specific due date/time
    # ------------------------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT    NOT NULL,          -- Slack user ID who owns this task
            title       TEXT    NOT NULL,          -- Task description
            due_at      TEXT,                      -- ISO-8601 datetime string (UTC)
            recurrence  TEXT,                      -- e.g. "weekly:wednesday"
            status      TEXT    NOT NULL DEFAULT 'pending',  -- pending | done | snoozed
            created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
            updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    task_columns = {
        row["name"] for row in cursor.execute("PRAGMA table_info(tasks)").fetchall()
    }
    if "recurrence" not in task_columns:
        cursor.execute("ALTER TABLE tasks ADD COLUMN recurrence TEXT")

    # ------------------------------------------------------------------
    # INBOX table
    # Stores tasks with NO due date — things to schedule later
    # ------------------------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS inbox (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT    NOT NULL,
            title       TEXT    NOT NULL,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # ------------------------------------------------------------------
    # REMINDERS table
    # Tracks which reminder notifications have been sent for each task
    # ------------------------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reminders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id     INTEGER NOT NULL REFERENCES tasks(id),
            stage       TEXT    NOT NULL,  -- "30min_before" | "at_time" | "15min_after" | "1hr_after"
            sent_at     TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    # ------------------------------------------------------------------
    # SETTINGS table
    # Per-user configuration (timezone, agenda time, etc.)
    # ------------------------------------------------------------------
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            user_id     TEXT PRIMARY KEY,
            timezone    TEXT NOT NULL DEFAULT 'UTC',
            agenda_time TEXT NOT NULL DEFAULT '08:00',  -- HH:MM in user's local time
            updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialized successfully.")
