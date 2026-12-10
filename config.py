"""Load configuration values from the local environment."""

import os

from dotenv import load_dotenv

load_dotenv()

CLICKUP_API_TOKEN = os.getenv("CLICKUP_API_TOKEN", "")
CLICKUP_LIST_ID = os.getenv("CLICKUP_LIST_ID", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "")
BOSS_TELEGRAM_ID = os.getenv("BOSS_TELEGRAM_ID", "")
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_APP_TOKEN = os.getenv("SLACK_APP_TOKEN", "")
BOSS_SLACK_USER_ID = os.getenv("BOSS_SLACK_USER_ID", "")

for _required_name, _required_value in (
    ("CLICKUP_API_TOKEN", CLICKUP_API_TOKEN),
    ("CLICKUP_LIST_ID", CLICKUP_LIST_ID),
):
    if not _required_value:
        raise ValueError(f"Missing required environment variable: {_required_name}")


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
