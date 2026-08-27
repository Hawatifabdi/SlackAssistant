"""
services/formatter.py
---------------------
Builds Slack Block Kit message payloads.
Block Kit is Slack's UI framework — it lets us create rich, interactive messages
with buttons, sections, and dividers.

Reference: https://api.slack.com/block-kit
"""

from typing import List, Optional
from utils.nlp_parser import format_due_date


def _recurrence_label(task: dict) -> str:
    recurrence = task.get("recurrence")
    if not recurrence:
        return ""
    if recurrence.startswith("weekly:"):
        parts = recurrence.split(":")
        weekday = parts[1].capitalize()
        until_label = ""
        if len(parts) >= 4 and parts[-2] == "until":
            until_label = f" until {parts[-1]}"
        return f" • repeats every {weekday}{until_label}"
    return " • repeats"


# ---------------------------------------------------------------------------
# Task list blocks
# ---------------------------------------------------------------------------

def task_list_blocks(tasks: List[dict], title: str, user_timezone: str = "UTC") -> List[dict]:
    """
    Build a Block Kit message showing a list of tasks.

    Args:
        tasks:         List of task dicts from the database
        title:         Section heading, e.g. "📋 Today's Tasks"
        user_timezone: For formatting due dates in the user's local time
    """
    blocks: List[dict] = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": title, "emoji": True},
        }
    ]

    if not tasks:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": "_No tasks here. You're all caught up! 🎉_"},
        })
        return blocks

    for task in tasks:
        due_label = format_due_date(task.get("due_at"), user_timezone)
        recurrence_label = _recurrence_label(task)
        status_emoji = "✅" if task["status"] == "done" else "⏰"

        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"{status_emoji} *#{task['id']}* {task['title']}\n"
                    f"_{due_label}{recurrence_label}_"
                ),
            },
            "accessory": {
                "type": "button",
                "text": {"type": "plain_text", "text": "✅ Done", "emoji": True},
                "value": str(task["id"]),
                "action_id": "mark_done",
                "style": "primary",
            },
        })

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": f"Total: {len(tasks)} task(s) • Type `done <id>` or click ✅ to complete",
            }
        ],
    })
    return blocks


def inbox_list_blocks(items: List[dict]) -> List[dict]:
    """Build a Block Kit message for inbox items (no due date)."""
    blocks: List[dict] = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "📥 Inbox — Tasks to Schedule", "emoji": True},
        }
    ]

    if not items:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": "_Your inbox is empty._"},
        })
        return blocks

    for item in items:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"• *#{item['id']}* {item['title']}",
            },
        })

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": "Tip: Schedule an inbox item with `reschedule <id> tomorrow 5pm`",
            }
        ],
    })
    return blocks


# ---------------------------------------------------------------------------
# Reminder blocks (with interactive buttons)
# ---------------------------------------------------------------------------

def reminder_blocks(task: dict, stage: str, user_timezone: str = "UTC") -> List[dict]:
    """
    Build a reminder notification with action buttons.

    stage controls the header message:
      - "30min_before" → "Due in 30 minutes"
      - "at_time"      → "Due now"
      - "15min_after"  → "15 minutes overdue"
      - "1hr_after"    → "1 hour overdue"
    """
    stage_labels = {
        "30min_before": "⏰ Reminder: Due in 30 minutes",
        "at_time":      "🔔 Task Due Now!",
        "15min_after":  "⚠️ Task is 15 minutes overdue",
        "1hr_after":    "🚨 Task is 1 hour overdue",
    }
    header = stage_labels.get(stage, "🔔 Reminder")
    due_label = format_due_date(task.get("due_at"), user_timezone)
    recurrence_label = _recurrence_label(task)

    return [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": header, "emoji": True},
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*{task['title']}*\n_{due_label}{recurrence_label}_",
            },
        },
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "✅ Done", "emoji": True},
                    "value": str(task["id"]),
                    "action_id": "mark_done",
                    "style": "primary",
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "💤 Snooze 15m", "emoji": True},
                    "value": f"{task['id']}:15",
                    "action_id": "snooze_task_15m",
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "💤 Snooze 1h", "emoji": True},
                    "value": f"{task['id']}:60",
                    "action_id": "snooze_task_1h",
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": "📅 Tomorrow", "emoji": True},
                    "value": str(task["id"]),
                    "action_id": "move_to_tomorrow",
                    "style": "danger",
                },
            ],
        },
        {"type": "divider"},
    ]


# ---------------------------------------------------------------------------
# Daily agenda blocks
# ---------------------------------------------------------------------------

def daily_agenda_blocks(
    tasks: List[dict],
    pending_count: int,
    user_timezone: str = "UTC",
) -> List[dict]:
    """Build the Good Morning daily agenda message."""
    from datetime import datetime
    day_name = datetime.utcnow().strftime("%A, %B %d")

    blocks: List[dict] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"🌅 Good morning! — {day_name}",
                "emoji": True,
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"You have *{len(tasks)}* task(s) due today and *{pending_count}* total pending.",
            },
        },
        {"type": "divider"},
    ]

    if tasks:
        task_lines = "\n".join(
            f"• *#{t['id']}* {t['title']} — _{format_due_date(t.get('due_at'), user_timezone)}_"
            for t in tasks
        )
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Today's Tasks:*\n{task_lines}"},
        })
    else:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": "_No tasks scheduled for today. Enjoy the day! ☀️_"},
        })

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [
            {"type": "mrkdwn", "text": "Type `/today`, `/upcoming`, or `/tasks` for your full list."}
        ],
    })
    return blocks


# ---------------------------------------------------------------------------
# Weekly review blocks
# ---------------------------------------------------------------------------

def weekly_review_blocks(
    completed: List[dict],
    pending: List[dict],
    overdue: List[dict],
    user_timezone: str = "UTC",
) -> List[dict]:
    """Build the Sunday evening weekly review message."""
    blocks: List[dict] = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "📊 Weekly Review", "emoji": True},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*✅ Completed this week:*\n{len(completed)}"},
                {"type": "mrkdwn", "text": f"*⏳ Still pending:*\n{len(pending)}"},
                {"type": "mrkdwn", "text": f"*🚨 Overdue:*\n{len(overdue)}"},
            ],
        },
        {"type": "divider"},
    ]

    if overdue:
        overdue_lines = "\n".join(f"• #{t['id']} {t['title']}" for t in overdue[:5])
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Overdue tasks:*\n{overdue_lines}"},
        })

    if pending:
        pending_lines = "\n".join(
            f"• #{t['id']} {t['title']} — _{format_due_date(t.get('due_at'), user_timezone)}_"
            for t in pending[:5]
        )
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Upcoming tasks:*\n{pending_lines}"},
        })

    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": "Have a great week ahead! 🚀"}],
    })
    return blocks


# ---------------------------------------------------------------------------
# Simple text helpers
# ---------------------------------------------------------------------------

def task_created_message(
    task_id: int,
    title: str,
    due_label: str,
    recurrence: Optional[str] = None,
) -> str:
    recurrence_label = ""
    if recurrence and recurrence.startswith("weekly:"):
        parts = recurrence.split(":")
        weekday = parts[1].capitalize()
        until_label = ""
        if len(parts) >= 4 and parts[-2] == "until":
            until_label = f" until {parts[-1]}"
        recurrence_label = f"\n_Repeats every {weekday}{until_label}_"
    return f"✅ Got it! Task *#{task_id}* created:\n*{title}*\n_{due_label}_{recurrence_label}"


def inbox_created_message(inbox_id: int, title: str) -> str:
    return (
        f"📥 Added to your Inbox as *#{inbox_id}*: *{title}*\n"
        f"_No due date — use `reschedule {inbox_id} <day> <time>` to schedule it._"
    )


def error_message(text: str) -> str:
    return f"❌ {text}"


def success_message(text: str) -> str:
    return f"✅ {text}"
