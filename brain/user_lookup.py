"""Resolve ClickUp assignee emails to Slack user IDs."""

import json
from pathlib import Path

from brain.messenger import Messenger

USER_MAP_PATH = Path(__file__).resolve().parents[1] / "user_map.json"


def resolve_slack_id(clickup_email: str, messenger: Messenger) -> str | None:
    """Resolve from the optional local map, then Slack email lookup."""
    email = clickup_email.casefold().strip()
    if USER_MAP_PATH.exists():
        try:
            mapping = json.loads(USER_MAP_PATH.read_text(encoding="utf-8"))
            for key, user_id in mapping.items():
                if str(key).casefold() == email and isinstance(user_id, str):
                    return user_id
        except (OSError, ValueError, AttributeError):
            pass
    return messenger.find_user_id_by_email(clickup_email)
