"""Run the Slack bot in Socket Mode."""

import logging
from datetime import datetime, timezone
from threading import Event

from apscheduler.schedulers.background import BackgroundScheduler
from slack_bolt.adapter.socket_mode import SocketModeHandler

from adapters.slack_adapter import create_app_with_messenger
from brain.reminders import process_due_followups
from brain.messenger import Messenger
from config import SLACK_APP_TOKEN, TIMEZONE_ZONE
from db.database import init_db

logger = logging.getLogger(__name__)


def _run_reminders(messenger: Messenger) -> None:
    """Run one reminder tick without allowing errors to stop the scheduler."""
    try:
        process_due_followups(datetime.now(timezone.utc), messenger)
    except Exception as error:
        logger.error("Reminder run failed (%s)", type(error).__name__)


def main() -> None:
    """Start the Slack connection and stop cleanly on Ctrl+C."""
    logging.basicConfig(level=logging.INFO)
    scheduler: BackgroundScheduler | None = None
    try:
        init_db()
        app, messenger = create_app_with_messenger()
        handler = SocketModeHandler(app, SLACK_APP_TOKEN)
        handler.connect()
        scheduler = BackgroundScheduler(timezone=TIMEZONE_ZONE)
        scheduler.add_job(
            _run_reminders,
            "interval",
            seconds=30,
            args=[messenger],
            max_instances=1,
            coalesce=True,
            id="followup_reminders",
        )
        scheduler.start()
        print("Reminder scheduler started")
        print("Bot is running")
        Event().wait()
    except KeyboardInterrupt:
        print("Bot stopped")
    finally:
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=True)
        if "handler" in locals():
            handler.close()


if __name__ == "__main__":
    main()
