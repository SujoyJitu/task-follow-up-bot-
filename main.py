"""Run the Slack bot in Socket Mode."""

import logging
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from threading import Event

from apscheduler.schedulers.background import BackgroundScheduler
from slack_bolt.adapter.socket_mode import SocketModeHandler

from adapters.slack_adapter import create_app_with_messenger
from brain.reminders import process_due_followups
from brain.updates import expire_stale_updates
from brain.messenger import Messenger
from config import (CLICKUP_API_TOKEN, CLICKUP_EFFECTIVE_LIST_IDS, LLM_API_KEY, LLM_MODEL,
                    OWNER_SLACK_USER_ID, SLACK_APP_TOKEN, SLACK_BOT_TOKEN, TIMEZONE_ZONE)
from db.database import init_db
from integrations.clickup import get_tasks
from production import AlertRateLimiter, acquire_lock
from scripts.backup_db import backup_database
from logging_setup import configure_logging

logger = logging.getLogger(__name__)
LOCK_PATH = Path(__file__).resolve().parent / "data" / "bot.lock"
_alert_limiter = AlertRateLimiter()
_owner_messenger: Messenger | None = None


def _alert_owner(exception_type: str) -> None:
    """Log and safely send a rate limited owner alert."""
    logger.error("Unhandled bot error: %s", exception_type)
    if not OWNER_SLACK_USER_ID or _owner_messenger is None:
        return
    _alert_limiter.run(lambda: _owner_messenger.send_dm(OWNER_SLACK_USER_ID, f"Bot error: {exception_type} (see logs)"))


def _uncaught_exception(exc_type: type[BaseException], exc_value: BaseException, exc_traceback: object) -> None:
    """Log an uncaught main-thread traceback and alert the owner."""
    logger.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))
    _alert_owner(exc_type.__name__)


def _thread_exception(args: threading.ExceptHookArgs) -> None:
    """Log an uncaught thread traceback and alert the owner."""
    logger.error("Uncaught thread exception", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    _alert_owner(args.exc_type.__name__)


def _startup_check(name: str, check: object) -> bool:
    """Run one startup check and print a secret-free result."""
    try:
        check()  # type: ignore[operator]
        print(f"{name}: OK")
        return True
    except Exception:
        print(f"{name}: FAIL")
        return False


def _self_check() -> bool:
    """Validate configuration and remote API access before connecting."""
    required = {
        "CLICKUP_API_TOKEN": CLICKUP_API_TOKEN,
        "CLICKUP_LIST_IDS or CLICKUP_LIST_ID": CLICKUP_EFFECTIVE_LIST_IDS,
        "SLACK_BOT_TOKEN": SLACK_BOT_TOKEN,
        "SLACK_APP_TOKEN": SLACK_APP_TOKEN,
        "OWNER_SLACK_USER_ID": OWNER_SLACK_USER_ID,
        "LLM_API_KEY": LLM_API_KEY,
        "LLM_MODEL": LLM_MODEL,
    }
    okay = True
    for name, value in required.items():
        passed = bool(value)
        print(f"{name}: {'OK' if passed else 'FAIL'}")
        okay = okay and passed
    if not okay:
        return False
    okay = _startup_check("ClickUp get list tasks", lambda: [get_tasks(item) for item in CLICKUP_EFFECTIVE_LIST_IDS]) and okay
    def slack_auth() -> None:
        from slack_sdk import WebClient
        result = WebClient(token=SLACK_BOT_TOKEN).auth_test()
        if not result.get("ok"):
            raise RuntimeError("Slack auth failed")
    okay = _startup_check("Slack auth.test", slack_auth) and okay
    return okay


def _scheduler_error(event: object) -> None:
    """Log an APScheduler job failure and alert the owner."""
    error = getattr(event, "exception", None)
    error_type = type(error).__name__ if error is not None else "JobError"
    if error is not None:
        logger.error("Scheduled job failed: %s", error_type, exc_info=(type(error), error, error.__traceback__))
    else:
        logger.error("Scheduled job failed: %s", error_type)
    _alert_owner(error_type)


def _run_reminders(messenger: Messenger) -> None:
    """Run one reminder tick without allowing errors to stop the scheduler."""
    try:
        process_due_followups(datetime.now(timezone.utc), messenger)
        expire_stale_updates(datetime.now(timezone.utc), messenger)
    except Exception as error:
        logger.exception("Reminder run failed (%s)", type(error).__name__)
        _alert_owner(type(error).__name__)


def main() -> None:
    """Start the Slack connection and stop cleanly on Ctrl+C."""
    configure_logging()
    sys.excepthook = _uncaught_exception
    threading.excepthook = _thread_exception
    scheduler: BackgroundScheduler | None = None
    lock_acquired = False
    try:
        lock_acquired = acquire_lock(LOCK_PATH)
        if not lock_acquired:
            print("Another instance is already running")
            return
        if not _self_check():
            print("Startup checks failed; exiting")
            return
        init_db()
        backup_database()
        app, messenger = create_app_with_messenger()
        global _owner_messenger
        _owner_messenger = messenger
        handler = SocketModeHandler(app, SLACK_APP_TOKEN)
        handler.connect()
        scheduler = BackgroundScheduler(timezone=TIMEZONE_ZONE)
        scheduler.add_listener(_scheduler_error, 0x4000)
        scheduler.add_job(
            _run_reminders,
            "interval",
            seconds=30,
            args=[messenger],
            max_instances=1,
            coalesce=True,
            id="followup_reminders",
        )
        scheduler.add_job(backup_database, "cron", hour=3, minute=0, id="database_backup")
        scheduler.start()
        try:
            messenger.send_dm(OWNER_SLACK_USER_ID, "Task Follow-up Bot started")
        except Exception as error:
            logger.error("Startup DM failed (%s)", type(error).__name__)
        print("Reminder scheduler started")
        print("Bot is running")
        Event().wait()
    except KeyboardInterrupt:
        print("Bot stopped")
    finally:
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=True)
        try:
            if "handler" in locals():
                handler.close()
        finally:
            if lock_acquired:
                try:
                    if LOCK_PATH.read_text(encoding="ascii").strip() == str(os.getpid()):
                        LOCK_PATH.unlink()
                except OSError:
                    logger.warning("Could not remove process lock")


if __name__ == "__main__":
    main()
