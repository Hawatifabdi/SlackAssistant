"""
handlers/action_handler.py
--------------------------
Handles interactive button clicks from Slack Block Kit messages.

Actions registered here:
  mark_done       — "✅ Done" button
  snooze_task     — "💤 Snooze 15m" and "💤 Snooze 1h" buttons
  move_to_tomorrow — "📅 Tomorrow" button
"""

import logging
import re
from models import mark_task_done, get_task, get_user_timezone
from services.reminder_service import snooze_task, move_task_to_tomorrow
from utils.nlp_parser import format_due_date

logger = logging.getLogger(__name__)


def register_action_handlers(app) -> None:
    """Register all action (button click) handlers. Called once at startup."""

    @app.action("mark_done")
    def handle_mark_done(ack, body, respond):
        """
        Called when the user clicks the ✅ Done button on a reminder or task list.
        body["actions"][0]["value"] contains the task ID.
        """
        ack()  # Always acknowledge actions within 3 seconds

        user_id = body["user"]["id"]
        task_id = int(body["actions"][0]["value"])

        task = get_task(task_id)
        if not task or task["user_id"] != user_id:
            respond(text="❌ Task not found or you don't have access to it.")
            return

        if mark_task_done(task_id):
            # Update the message in place — replace the reminder with a success note
            respond(
                replace_original=True,
                text=f"✅ Great job! Task *#{task_id}* *{task['title']}* is done! 🎉",
            )
            logger.info(f"Task #{task_id} marked done by {user_id} via button")
        else:
            respond(text="❌ Could not mark task as done. Please try again.")

    @app.action(re.compile(r"^snooze_task_(15m|1h)$"))
    def handle_snooze(ack, body, respond):
        """
        Called when the user clicks a Snooze button.
        The button value is "<task_id>:<minutes>" e.g. "3:15" or "3:60"
        """
        ack()

        user_id = body["user"]["id"]
        value   = body["actions"][0]["value"]  # e.g. "3:15"

        try:
            task_id, minutes = value.split(":")
            task_id = int(task_id)
            minutes = int(minutes)
        except ValueError:
            respond(text="❌ Invalid snooze value.")
            return

        task = get_task(task_id)
        if not task or task["user_id"] != user_id:
            respond(text="❌ Task not found.")
            return

        updated = snooze_task(task_id, minutes)
        if updated:
            user_tz   = get_user_timezone(user_id)
            due_label = format_due_date(updated.get("due_at"), user_tz)
            label     = "15 minutes" if minutes == 15 else "1 hour"
            respond(
                replace_original=True,
                text=f"💤 Snoozed! *{task['title']}* rescheduled for _{due_label}_ (+{label}).",
            )
            logger.info(f"Task #{task_id} snoozed {minutes}min by {user_id}")
        else:
            respond(text="❌ Could not snooze task.")

    @app.action("move_to_tomorrow")
    def handle_move_tomorrow(ack, body, respond):
        """Called when the user clicks the 📅 Tomorrow button."""
        ack()

        user_id = body["user"]["id"]
        task_id = int(body["actions"][0]["value"])

        task = get_task(task_id)
        if not task or task["user_id"] != user_id:
            respond(text="❌ Task not found.")
            return

        updated = move_task_to_tomorrow(task_id)
        if updated:
            user_tz   = get_user_timezone(user_id)
            due_label = format_due_date(updated.get("due_at"), user_tz)
            respond(
                replace_original=True,
                text=f"📅 Moved! *{task['title']}* is now due _{due_label}_.",
            )
            logger.info(f"Task #{task_id} moved to tomorrow by {user_id}")
        else:
            respond(text="❌ Could not move task to tomorrow.")
