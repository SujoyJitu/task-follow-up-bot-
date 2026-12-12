"""Send due follow-up reminders and escalate unanswered requests."""

import logging
import re
from datetime import datetime, timedelta, timezone

from brain import texts
from brain.messenger import Messenger
from config import (
    ESCALATION_WAIT_MINUTES,
    QUIET_HOURS_END,
    QUIET_HOURS_START,
    REMINDER_INTERVALS_MINUTES,
    TIMEZONE_ZONE,
)
from db.database import list_pending_followups, mark_escalated, mark_reminded

logger = logging.getLogger(__name__)


def _as_utc(value: datetime) -> datetime:
    """Return a datetime normalized to UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_utc(value: str) -> datetime:
    """Parse an ISO timestamp as UTC."""
    return _as_utc(datetime.fromisoformat(value))


def _inside_quiet_hours(now_utc: datetime) -> bool:
    """Check the configured quiet-hours window in the local timezone."""
    if QUIET_HOURS_START == QUIET_HOURS_END:
        return False
    local_hour = now_utc.astimezone(TIMEZONE_ZONE).hour
    if QUIET_HOURS_START < QUIET_HOURS_END:
        return QUIET_HOURS_START <= local_hour < QUIET_HOURS_END
    return local_hour >= QUIET_HOURS_START or local_hour < QUIET_HOURS_END


def _error_code(error: Exception) -> str:
    """Return a short safe error code without exception details."""
    value = getattr(error, "error_code", None) or type(error).__name__
    return re.sub(r"[^A-Za-z0-9_-]", "", str(value))[:48] or "slack_error"


def process_due_followups(now_utc: datetime, messenger: Messenger) -> dict[str, int | bool]:
    """Send reminders due at the supplied time, without sleeping."""
    now = _as_utc(now_utc)
    pending = list_pending_followups()
    if _inside_quiet_hours(now):
        return {"reminded": 0, "escalated": 0, "skipped_quiet": True}

    reminded = 0
    escalated = 0
    for followup in pending:
        followup_id = int(followup["id"])
        count = int(followup.get("reminder_count") or 0)
        if count < len(REMINDER_INTERVALS_MINUTES):
            contact_value = followup.get("last_reminder_at") if count else followup["created_at"]
            contact_at = _parse_utc(contact_value or followup["created_at"])
            due_at = contact_at + timedelta(minutes=REMINDER_INTERVALS_MINUTES[count])
            if now < due_at:
                continue
            reminder_number = count + 1
            message = texts.reminder_assignee(
                reminder_number,
                str(followup.get("assignee_name") or "there"),
                str(followup.get("asked_by_name") or "The requester"),
                str(followup.get("task_name") or "Untitled task"),
                texts.elapsed_text(followup["created_at"], now),
            )
            try:
                messenger.send_dm(str(followup["assignee_slack_id"]), message)
            except Exception as error:
                logger.exception(
                    "reminder DM failed followup_id=%s code=%s",
                    followup_id, _error_code(error),
                )
                continue
            mark_reminded(followup_id, now.isoformat())
            logger.info("followup id=%s action=reminder_%s", followup_id, reminder_number)
            reminded += 1
            continue

        last_reminder = followup.get("last_reminder_at")
        if not last_reminder:
            continue
        escalation_at = _parse_utc(last_reminder) + timedelta(minutes=ESCALATION_WAIT_MINUTES)
        if now < escalation_at:
            continue
        message = texts.escalation_message(
            str(followup.get("assignee_name") or "The assignee"),
            str(followup.get("task_name") or "Untitled task"),
            count,
            texts.elapsed_text(followup["created_at"], now),
        )
        try:
            messenger.send_channel_message(
                str(followup.get("channel_id") or ""), message, followup.get("thread_id")
            )
        except Exception as error:
            logger.exception(
                "escalation send failed followup_id=%s code=%s",
                followup_id, _error_code(error),
            )
            continue
        mark_escalated(followup_id)
        logger.info("followup id=%s action=escalated", followup_id)
        escalated += 1

    return {"reminded": reminded, "escalated": escalated, "skipped_quiet": False}
