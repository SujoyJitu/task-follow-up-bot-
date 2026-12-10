"""Slack Socket Mode adapter and message sending helpers."""

import logging
import re
from typing import Any

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from brain.handler import handle_message
from config import SLACK_APP_TOKEN, SLACK_BOT_TOKEN, validate_slack_config
from models.common import CommonMessage

logger = logging.getLogger(__name__)
_user_email_cache: dict[str, str | None] = {}


def _log_handler_error(error: Exception) -> None:
    """Log an error class without including potentially sensitive details."""
    logger.error("Slack handler failed (%s)", type(error).__name__)


def send_dm(user_id: str, text: str) -> None:
    """Open a direct conversation and send a message to a user."""
    client = WebClient(token=SLACK_BOT_TOKEN)
    conversation = client.conversations_open(users=user_id)
    channel_id = conversation["channel"]["id"]
    client.chat_postMessage(channel=channel_id, text=text)


def send_channel_message(
    channel_id: str, text: str, thread_id: str | None = None
) -> None:
    """Send a message to a channel, optionally in a thread."""
    client = WebClient(token=SLACK_BOT_TOKEN)
    client.chat_postMessage(channel=channel_id, text=text, thread_ts=thread_id)


def get_user_email(user_id: str) -> str | None:
    """Look up a Slack user's email once and cache it in memory."""
    if user_id not in _user_email_cache:
        try:
            user = WebClient(token=SLACK_BOT_TOKEN).users_info(user=user_id)["user"]
            _user_email_cache[user_id] = user.get("profile", {}).get("email")
        except Exception as error:
            _log_handler_error(error)
            _user_email_cache[user_id] = None
    return _user_email_cache[user_id]


def create_app() -> App:
    """Create the Slack Bolt app and register message handlers."""
    validate_slack_config()
    app = App(token=SLACK_BOT_TOKEN)
    try:
        bot_user_id = app.client.auth_test()["user_id"]
    except Exception as error:
        _log_handler_error(error)
        raise RuntimeError("Unable to identify the Slack bot user") from None

    @app.event("app_mention")
    def handle_app_mention(event: dict[str, Any], say: Any) -> None:
        """Normalize a Slack mention, forward it, and reply in its thread."""
        try:
            sender_id = str(event.get("user", ""))
            try:
                user = app.client.users_info(user=sender_id)["user"]
                sender_name = user.get("profile", {}).get("display_name") or user.get(
                    "real_name"
                ) or user.get("name") or sender_id
            except Exception:
                sender_name = sender_id
            text = re.sub(rf"<@{re.escape(bot_user_id)}>", "", event.get("text", "")).strip()
            mentioned_user_ids = list(dict.fromkeys(
                user_id for user_id in re.findall(r"<@([A-Z0-9]+)(?:\|[^>]*)?>", event.get("text", ""))
                if user_id != bot_user_id
            ))
            thread_id = event.get("thread_ts") or event.get("ts")
            msg = CommonMessage(
                platform="slack",
                chat_id=str(event.get("channel", "")),
                sender_id=sender_id,
                sender_name=sender_name,
                text=text,
                timestamp=str(event.get("ts", "")),
                is_mention=True,
                is_dm=False,
                thread_id=thread_id,
                mentioned_user_ids=mentioned_user_ids,
            )
            reply = handle_message(msg)
            if reply:
                say(text=reply, thread_ts=thread_id)
        except Exception as error:
            _log_handler_error(error)

    @app.event("message")
    def handle_direct_message(event: dict[str, Any], say: Any) -> None:
        """Forward eligible direct messages and acknowledge them."""
        try:
            if event.get("channel_type") != "im":
                return
            if event.get("subtype") is not None:
                return
            sender_id = str(event.get("user", ""))
            if not sender_id or sender_id == bot_user_id or event.get("bot_id"):
                return
            text = str(event.get("text", "")).strip()
            if not text:
                return
            try:
                user = app.client.users_info(user=sender_id)["user"]
                sender_name = user.get("profile", {}).get("display_name") or user.get(
                    "real_name"
                ) or user.get("name") or sender_id
            except Exception:
                sender_name = sender_id
            thread_id = event.get("thread_ts")
            msg = CommonMessage(
                platform="slack",
                chat_id=str(event.get("channel", "")),
                sender_id=sender_id,
                sender_name=sender_name,
                text=text,
                timestamp=str(event.get("ts", "")),
                is_mention=False,
                is_dm=True,
                thread_id=thread_id,
            )
            reply = handle_message(msg)
            if reply:
                say(text=reply, thread_ts=thread_id)
        except Exception as error:
            _log_handler_error(error)

    return app


def start_socket_mode() -> None:
    """Start the Bolt app using Slack Socket Mode."""
    app = create_app()
    SocketModeHandler(app, SLACK_APP_TOKEN).start()
