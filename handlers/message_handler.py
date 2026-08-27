"""
handlers/message_handler.py
----------------------------
Handles regular Slack messages (not commands or actions).
When a user sends a message, we try to parse it as a task.

Supported message formats:
  "remind me to study Rust at 7pm"
  "submit Bitcoin application tomorrow at 5pm"
  "finish portfolio next Friday at 3pm"
  "learn open source"   ← no date → goes to Inbox
"""

import logging
import re
from models import create_task, add_to_inbox, get_user_timezone
from utils.nlp_parser import (
    parse_task_message,
    parse_weekly_recurrence_message,
    format_due_date,
)
from services.formatter import task_created_message, inbox_created_message, error_message

logger = logging.getLogger(__name__)

# Commands that should NOT be treated as new tasks
# (these are handled by their own handlers)
COMMAND_PREFIXES = re.compile(
    r"^(done|complete|move|reschedule|/today|/upcoming|/tasks|/inbox|/help)\b",
    re.IGNORECASE,
)


def register_message_handler(app) -> None:
    """
    Register the message event listener with the Slack Bolt app.
    This is called once at startup from app.py.
    """

    @app.message()
    def handle_message(message, say, logger):
        """
        Triggered whenever the bot receives a direct message.
        Parses the text and either creates a task or puts it in the inbox.
        """
        text    = message.get("text", "").strip()
        user_id = message.get("user")

        if not text or not user_id:
            return

        # Skip messages that look like commands
        if COMMAND_PREFIXES.match(text):
            return

        # Skip bot messages (prevent infinite loops)
        if message.get("bot_id"):
            return

        logger.info(f"Message from {user_id}: '{text}'")

        try:
            user_tz = get_user_timezone(user_id)
            title, due_at, recurrence = parse_weekly_recurrence_message(
                text,
                user_timezone=user_tz,
            )

            if not recurrence:
                title, due_at = parse_task_message(text, user_timezone=user_tz)

            if due_at:
                # Has a date → create a scheduled task
                task_id   = create_task(user_id, title, due_at, recurrence=recurrence)
                due_label = format_due_date(due_at.isoformat(), user_tz)
                say(task_created_message(task_id, title, due_label, recurrence))
            else:
                # No date → goes to inbox for later scheduling
                inbox_id = add_to_inbox(user_id, title)
                say(inbox_created_message(inbox_id, title))

        except Exception as e:
            logger.error(f"Error handling message from {user_id}: {e}", exc_info=True)
            say(error_message("Something went wrong. Please try again."))
