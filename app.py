"""
app.py
------
Entry point for the Personal Assistant Slack Bot.

How it works:
  1. Loads environment variables from .env
  2. Initializes the SQLite database (creates tables if needed)
  3. Creates the Slack Bolt app and registers all handlers
  4. Starts the background scheduler (reminders, agenda, weekly review)
  5. Starts the Slack app in Socket Mode (no public URL needed)

Socket Mode means the bot connects to Slack over WebSocket — great for
development and personal use because you don't need to expose a server.
"""

import logging
import os
import sys

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

# ---------------------------------------------------------------------------
# Load .env before anything else
# ---------------------------------------------------------------------------
load_dotenv()

# ---------------------------------------------------------------------------
# Configure logging — INFO level shows useful messages without being too noisy
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),          # Print to console
        logging.FileHandler("assistant.log"),        # Also save to file
    ],
)
logger = logging.getLogger(__name__)


def validate_env() -> None:
    """Check that required environment variables are set."""
    required = ["SLACK_BOT_TOKEN", "SLACK_APP_TOKEN"]
    missing  = [k for k in required if not os.getenv(k)]
    if missing:
        logger.error(f"Missing required environment variables: {', '.join(missing)}")
        logger.error("Please copy .env.example to .env and fill in your credentials.")
        sys.exit(1)


def create_app() -> App:
    """Create and configure the Slack Bolt application."""
    app = App(token=os.environ["SLACK_BOT_TOKEN"])

    # Register all event, command, and action handlers
    from handlers import (
        register_message_handler,
        register_command_handlers,
        register_action_handlers,
    )
    register_message_handler(app)
    register_command_handlers(app)
    register_action_handlers(app)

    logger.info("All handlers registered.")
    return app


def main() -> None:
    """Main entry point — validates config, inits DB, starts everything."""

    # 1. Validate environment
    validate_env()

    # 2. Initialize database (creates tables if they don't exist)
    from database import init_db
    init_db()
    logger.info("Database ready.")

    # 3. Create the Slack app
    app = create_app()

    # 4. Start the background scheduler
    from schedulers import start_scheduler
    scheduler = start_scheduler(app.client)  # Pass the Slack WebClient
    logger.info("Background scheduler started.")

    # 5. Start the bot using Socket Mode
    # Socket Mode uses SLACK_APP_TOKEN (xapp-...) for the WebSocket connection
    # and SLACK_BOT_TOKEN (xoxb-...) for the Slack API calls
    logger.info("Starting Slack bot in Socket Mode...")
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])

    try:
        handler.start()  # Blocks here — the bot runs until interrupted
    except KeyboardInterrupt:
        logger.info("Bot stopped by user (Ctrl+C).")
    finally:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler shut down. Goodbye!")


if __name__ == "__main__":
    main()
