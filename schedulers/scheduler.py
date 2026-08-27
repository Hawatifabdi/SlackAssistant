"""
schedulers/scheduler.py
-----------------------
Sets up all recurring background jobs using APScheduler.

Jobs:
  1. reminder_check   — runs every minute, sends task reminders
  2. daily_agenda     — runs every morning (configurable time), sends today's tasks
  3. weekly_review    — runs every Sunday evening, sends the weekly summary
"""

import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def start_scheduler(slack_client) -> BackgroundScheduler:
    """
    Create and start the background scheduler.
    Returns the scheduler instance (keep a reference so it isn't garbage-collected).
    """
    scheduler = BackgroundScheduler(timezone="UTC")

    # ------------------------------------------------------------------
    # Job 1: Check and send task reminders every minute
    # ------------------------------------------------------------------
    scheduler.add_job(
        func=_reminder_job,
        trigger="interval",
        minutes=1,
        id="reminder_check",
        kwargs={"slack_client": slack_client},
        max_instances=1,           # Don't overlap if a run takes too long
        coalesce=True,             # Skip missed runs instead of catching up
    )

    # ------------------------------------------------------------------
    # Job 2: Daily agenda — every day at the configured time
    # ------------------------------------------------------------------
    agenda_time = os.getenv("DAILY_AGENDA_TIME", "08:00")
    agenda_hour, agenda_minute = agenda_time.split(":")
    scheduler.add_job(
        func=_daily_agenda_job,
        trigger=CronTrigger(hour=int(agenda_hour), minute=int(agenda_minute)),
        id="daily_agenda",
        kwargs={"slack_client": slack_client},
        max_instances=1,
    )

    # ------------------------------------------------------------------
    # Job 3: Weekly review — every Sunday at the configured time
    # ------------------------------------------------------------------
    review_time = os.getenv("WEEKLY_REVIEW_TIME", "19:00")
    review_day  = int(os.getenv("WEEKLY_REVIEW_DAY", "6"))  # 0=Mon, 6=Sun
    review_hour, review_minute = review_time.split(":")
    # APScheduler uses 0=Mon .. 6=Sun, same as Python's weekday()
    day_abbr = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][review_day]
    scheduler.add_job(
        func=_weekly_review_job,
        trigger=CronTrigger(
            day_of_week=day_abbr,
            hour=int(review_hour),
            minute=int(review_minute),
        ),
        id="weekly_review",
        kwargs={"slack_client": slack_client},
        max_instances=1,
    )

    scheduler.start()
    logger.info(
        f"Scheduler started. "
        f"Daily agenda at {agenda_time} UTC, "
        f"weekly review on {day_abbr} at {review_time} UTC."
    )
    return scheduler


# ---------------------------------------------------------------------------
# Job functions — these are called by APScheduler
# ---------------------------------------------------------------------------

def _reminder_job(slack_client) -> None:
    """Called every minute to send task reminders."""
    from services.reminder_service import check_and_send_reminders
    try:
        check_and_send_reminders(slack_client)
    except Exception as e:
        logger.error(f"Reminder job error: {e}", exc_info=True)


def _daily_agenda_job(slack_client) -> None:
    """Send the morning agenda to all users who have tasks."""
    from models import get_all_user_ids, get_tasks_due_today, get_tasks_for_user, get_user_timezone
    from services.formatter import daily_agenda_blocks

    logger.info("Running daily agenda job")
    user_ids = get_all_user_ids()

    # Also send to the primary user from .env if not already in the list
    primary_user = os.getenv("SLACK_USER_ID")
    if primary_user and primary_user not in user_ids:
        user_ids.append(primary_user)

    for user_id in user_ids:
        try:
            user_tz = get_user_timezone(user_id)
            today_tasks  = get_tasks_due_today(user_id)
            all_pending  = get_tasks_for_user(user_id, status="pending")
            blocks = daily_agenda_blocks(today_tasks, len(all_pending), user_tz)
            slack_client.chat_postMessage(
                channel=user_id,
                blocks=blocks,
                text="Good morning! Here's your agenda for today.",
            )
            logger.info(f"Sent daily agenda to {user_id}")
        except Exception as e:
            logger.error(f"Failed to send agenda to {user_id}: {e}")


def _weekly_review_job(slack_client) -> None:
    """Send the Sunday evening weekly review to all users."""
    from models import (
        get_all_user_ids, get_completed_this_week,
        get_tasks_for_user, get_overdue_tasks, get_user_timezone,
    )
    from services.formatter import weekly_review_blocks

    logger.info("Running weekly review job")
    user_ids = get_all_user_ids()

    primary_user = os.getenv("SLACK_USER_ID")
    if primary_user and primary_user not in user_ids:
        user_ids.append(primary_user)

    for user_id in user_ids:
        try:
            user_tz   = get_user_timezone(user_id)
            completed = get_completed_this_week(user_id)
            pending   = get_tasks_for_user(user_id, status="pending")
            overdue   = get_overdue_tasks(user_id)
            blocks    = weekly_review_blocks(completed, pending, overdue, user_tz)
            slack_client.chat_postMessage(
                channel=user_id,
                blocks=blocks,
                text="Your weekly review is ready!",
            )
            logger.info(f"Sent weekly review to {user_id}")
        except Exception as e:
            logger.error(f"Failed to send weekly review to {user_id}: {e}")
