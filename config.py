"""Load configuration values from the local environment."""

import os

from dotenv import load_dotenv

load_dotenv()

CLICKUP_API_TOKEN = os.getenv("CLICKUP_API_TOKEN", "")
CLICKUP_LIST_ID = os.getenv("CLICKUP_LIST_ID", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
BOSS_TELEGRAM_ID = os.getenv("BOSS_TELEGRAM_ID", "")

for _required_name, _required_value in (
    ("CLICKUP_API_TOKEN", CLICKUP_API_TOKEN),
    ("CLICKUP_LIST_ID", CLICKUP_LIST_ID),
):
    if not _required_value:
        raise ValueError(f"Missing required environment variable: {_required_name}")
