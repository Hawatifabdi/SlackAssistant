"""
handlers/command_handler.py
---------------------------
Handles text commands typed by the user:

  /today             — tasks due today
  /upcoming          — tasks in the next 7 days
  /tasks             — all pending tasks
  /inbox             — inbox items (no due date)
  /help              — show help

  done <id>          — mark task as complete
  complete <id>      — same as done
  move <id> <date>   — reschedule a task
  reschedule <id> <date>  — same as move
"""

import logging
import re
from datetime import datetime, timezone

from models import (
    get_tasks_due_today, get_upcoming_tasks, get_tasks_for_user,
    get_inbox, mark_task_done, reschedule_task,
    get_user_timezone, get_task,
)
from utils.nlp_parser import parse_task_message, format_due_date
from services.formatter import (
    task_list_blocks, inbox_list_blocks,
    success_message, error_message,
)

logger = logging.getLogger(__name__)

# Regex for commands like "done 3", "complete 5", "move 2 tomorrow 5pm"
DONE_PATTERN       = re.compile(r"^(done|complete)\s+(\d+)$", re.IGNORECASE)
RESCHEDULE_PATTERN = re.compile(r"^(move|reschedule)\s+(\d+)\s+(.+)$", re.IGNORECASE)


def register_command_handlers(app) -> None:
    """
    Register all command listeners. Called once at startup from app.py.
    We use app.message() with regex patterns to match commands sent as DMs.
    We also register /slash commands if configured.
    """

    # ------------------------------------------------------------------
    # Slash commands — /today, /upcoming, /tasks, /inbox, /help
    # ------------------------------------------------------------------

    @app.command("/today")
    def handle_today(ack, respond, command):
        ack()
        user_id = command["user_id"]
        user_tz = get_user_timezone(user_id)
        tasks   = get_tasks_due_today(user_id)
        respond(blocks=task_list_blocks(tasks, "📅 Today's Tasks", user_tz))

    @app.command("/upcoming")
    def handle_upcoming(ack, respond, command):
        ack()
        user_id = command["user_id"]
        user_tz = get_user_timezone(user_id)
        tasks   = get_upcoming_tasks(user_id, days=7)
        respond(blocks=task_list_blocks(tasks, "📆 Upcoming Tasks (Next 7 Days)", user_tz))

    @app.command("/tasks")
    def handle_tasks(ack, respond, command):
        ack()
        user_id = command["user_id"]
        user_tz = get_user_timezone(user_id)
        tasks   = get_tasks_for_user(user_id, status="pending")
        respond(blocks=task_list_blocks(tasks, "📋 All Pending Tasks", user_tz))

    @app.command("/inbox")
    def handle_inbox(ack, respond, command):
        ack()
        user_id = command["user_id"]
        items   = get_inbox(user_id)
        respond(blocks=inbox_list_blocks(items))

    @app.command("/help")
    def handle_help(ack, respond, command):
        ack()
        respond(text=_help_text())

    # ------------------------------------------------------------------
    # Text-based commands sent as DMs (no slash prefix required)
    # ------------------------------------------------------------------

    @app.message(DONE_PATTERN)
    def handle_done(message, say, context):
        """Mark a task as done. E.g. 'done 3' or 'complete 5'"""
        user_id = message["user"]
        task_id = int(context["matches"][1])  # Second capture group = task ID

        task = get_task(task_id)
        if not task or task["user_id"] != user_id:
            say(error_message(f"Task #{task_id} not found."))
            return

        if mark_task_done(task_id):
            say(success_message(f"Task #{task_id} *{task['title']}* marked as done! 🎉"))
        else:
            say(error_message(f"Could not mark task #{task_id} as done."))

    @app.message(RESCHEDULE_PATTERN)
    def handle_reschedule(message, say, context):
        """
        Reschedule a task. E.g.:
          'move 3 tomorrow 5pm'
          'reschedule 2 next Friday 2pm'
        """
        user_id  = message["user"]
        task_id  = int(context["matches"][1])
        date_str = context["matches"][2]

        task = get_task(task_id)
        if not task or task["user_id"] != user_id:
            say(error_message(f"Task #{task_id} not found."))
            return

        user_tz = get_user_timezone(user_id)
        # Re-use our NLP parser on just the date portion
        _, new_due = parse_task_message(date_str, user_timezone=user_tz)

        if not new_due:
            say(error_message(
                f"Couldn't understand the date '{date_str}'. "
                "Try something like `tomorrow 5pm` or `next Friday 2pm`."
            ))
            return

        reschedule_task(task_id, new_due)
        # Clear old reminder records so new ones fire at the right time
        from database import get_connection
        conn = get_connection()
        conn.execute("DELETE FROM reminders WHERE task_id = ?", (task_id,))
        conn.commit()
        conn.close()

        due_label = format_due_date(new_due.isoformat(), user_tz)
        say(success_message(f"Task #{task_id} *{task['title']}* rescheduled to _{due_label}_."))

    # ------------------------------------------------------------------
    # Help text for messages too (when someone types "help" as a DM)
    # ------------------------------------------------------------------

    @app.message(re.compile(r"^help$", re.IGNORECASE))
    def handle_help_message(message, say):
        say(text=_help_text())


def _help_text() -> str:
    return """
*🤖 Personal Assistant Bot — Help*

*Creating Tasks:*
• `remind me to study Rust at 7pm` — task due today at 7 PM
• `submit report tomorrow at 5pm` — task due tomorrow
• `finish portfolio next Friday at 3pm` — task on next Friday
• `remind me to stretch every Wednesday at 9pm` — repeats weekly
• `remind me to check budget every Monday at 9pm for a month` — repeats weekly, then stops
• `learn open source` — no date → goes to Inbox

*Listing Tasks:*
• `/today` — tasks due today
• `/upcoming` — tasks in the next 7 days
• `/tasks` — all pending tasks
• `/inbox` — inbox (tasks without a due date)

*Completing Tasks:*
• `done <id>` — e.g. `done 3`
• `complete <id>` — same as done

*Rescheduling:*
• `move <id> tomorrow 5pm` — e.g. `move 3 tomorrow 5pm`
• `reschedule <id> next Friday 2pm`

*Automatic Reminders:*
You'll get DM reminders at:
  • 30 minutes before due time
  • At the due time (with Done / Snooze buttons)
  • 15 minutes overdue
  • 1 hour overdue

*Daily & Weekly:*
  • Morning agenda every day at your configured time
  • Weekly review every Sunday evening
"""
