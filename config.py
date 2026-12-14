"""Load configuration values from the local environment."""

import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from production import parse_list_ids

load_dotenv()

CLICKUP_API_TOKEN = os.getenv("CLICKUP_API_TOKEN", "")
CLICKUP_LIST_ID = os.getenv("CLICKUP_LIST_ID", "")
CLICKUP_LIST_IDS = parse_list_ids(os.getenv("CLICKUP_LIST_IDS", ""))
CLICKUP_EFFECTIVE_LIST_IDS = parse_list_ids(os.getenv("CLICKUP_LIST_IDS", ""), CLICKUP_LIST_ID)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "")
BOSS_TELEGRAM_ID = os.getenv("BOSS_TELEGRAM_ID", "")
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_APP_TOKEN = os.getenv("SLACK_APP_TOKEN", "")
BOSS_SLACK_USER_ID = os.getenv("BOSS_SLACK_USER_ID", "")
OWNER_SLACK_USER_ID = os.getenv("OWNER_SLACK_USER_ID", "") or BOSS_SLACK_USER_ID
TIMEZONE = os.getenv("TIMEZONE", "Asia/Dhaka") or "Asia/Dhaka"
try:
    TIMEZONE_ZONE = ZoneInfo(TIMEZONE)
except (ZoneInfoNotFoundError, ValueError) as error:
    raise ValueError(f"Invalid TIMEZONE: {TIMEZONE}") from error


def _int_setting(
    name: str, default: int, minimum: int, maximum: int | None = None
) -> int:
    """Read and validate an integer environment setting."""
    raw_value = os.getenv(name, str(default)) or str(default)
    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"{minimum} or greater" if maximum is None else f"between {minimum} and {maximum}"
        raise ValueError(f"{name} must be {bound}")
    return value


_interval_value = os.getenv("REMINDER_INTERVALS_MINUTES", "30,120,1440") or "30,120,1440"
try:
    REMINDER_INTERVALS_MINUTES = tuple(int(part.strip()) for part in _interval_value.split(","))
except ValueError as error:
    raise ValueError("REMINDER_INTERVALS_MINUTES must be comma-separated integers") from error
if not REMINDER_INTERVALS_MINUTES or any(value < 0 for value in REMINDER_INTERVALS_MINUTES):
    raise ValueError("REMINDER_INTERVALS_MINUTES must contain non-negative integers")
ESCALATION_WAIT_MINUTES = _int_setting("ESCALATION_WAIT_MINUTES", 1440, 0)
CLICKUP_IN_PROGRESS_STATUS = os.getenv("CLICKUP_IN_PROGRESS_STATUS", "in progress")
CLICKUP_SUBMITTED_STATUS = os.getenv("CLICKUP_SUBMITTED_STATUS", "")
CLICKUP_SET_DUE_DATE_FROM_ETA = os.getenv("CLICKUP_SET_DUE_DATE_FROM_ETA", "false").casefold() == "true"
CONFIRM_EXPIRE_MINUTES = _int_setting("CONFIRM_EXPIRE_MINUTES", 30, 1)
QUIET_HOURS_START = _int_setting("QUIET_HOURS_START", 22, 0, 23)
QUIET_HOURS_END = _int_setting("QUIET_HOURS_END", 8, 0, 23)

def validate_slack_config() -> None:
    """Raise a clear error when required Slack settings are missing."""
    for name, value in (
        ("SLACK_BOT_TOKEN", SLACK_BOT_TOKEN),
        ("SLACK_APP_TOKEN", SLACK_APP_TOKEN),
        ("BOSS_SLACK_USER_ID", BOSS_SLACK_USER_ID),
    ):
        if not value:
            raise ValueError(f"Missing required environment variable: {name}")


def require_llm_config() -> tuple[str, str]:
    """Return LLM settings, raising only when the LLM is first used."""
    if not LLM_API_KEY:
        raise ValueError("Missing required environment variable: LLM_API_KEY")
    if not LLM_MODEL:
        raise ValueError("Missing required environment variable: LLM_MODEL")
    return LLM_API_KEY, LLM_MODEL
