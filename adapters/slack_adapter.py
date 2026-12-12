"""Slack Socket Mode adapter and message sending helpers."""

import logging
import re
from typing import Any

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from brain.handler import handle_message
from brain import updates as update_brain
from db.database import get_update
from brain.messenger import Messenger
from config import SLACK_APP_TOKEN, SLACK_BOT_TOKEN, validate_slack_config
from models.common import CommonMessage

logger = logging.getLogger(__name__)
_user_email_cache: dict[str, str | None] = {}
_user_id_email_cache: dict[str, str | None] = {}


def _log_handler_error(error: Exception) -> None:
    """Log an error class without including potentially sensitive details."""
    logger.exception("Slack handler failed (%s)", type(error).__name__)


class SlackMessageError(Exception):
    """A safe, short error code from a failed Slack message operation."""

    def __init__(self, error_code: str) -> None:
        self.error_code = error_code
        super().__init__(error_code)


class SlackDMError(SlackMessageError):
    """A safe, short error code from a failed Slack DM operation."""


def _slack_error_code(response: Any) -> str | None:
    """Extract a Slack error code without including response details."""
    if hasattr(response, "get") and response.get("ok") is False:
        code = response.get("error")
        return re.sub(r"[^A-Za-z0-9_-]", "", str(code))[:48] if code else "slack_error"
    return None


class SlackMessenger:
    """Slack implementation of the brain messaging protocol."""

    def __init__(self, client: WebClient | None = None) -> None:
        self.client = client or WebClient(token=SLACK_BOT_TOKEN)

    def send_dm(self, user_id: str, text: str) -> None:
        """Open a direct conversation and send a message to a user."""
        try:
            conversation = self.client.conversations_open(users=user_id)
            code = _slack_error_code(conversation)
            if code:
                raise SlackDMError(code)
            channel_id = conversation["channel"]["id"]
            if not channel_id:
                raise SlackDMError("channel_not_found")
            response = self.client.chat_postMessage(channel=channel_id, text=text)
            code = _slack_error_code(response)
            if code:
                raise SlackDMError(code)
        except SlackDMError as error:
            logger.exception("Slack DM failed: %s", error.error_code)
            raise
        except Exception as error:
            error_response = getattr(error, "response", None)
            code = error_response.get("error") if hasattr(error_response, "get") else None
            safe_code = str(code) if code else type(error).__name__
            safe_code = re.sub(r"[^A-Za-z0-9_-]", "", safe_code)[:48] or "slack_error"
            logger.exception("Slack DM failed: %s", safe_code)
            raise SlackDMError(safe_code) from None

    def send_channel_message(
        self, channel_id: str, text: str, thread_id: str | None = None
    ) -> None:
        """Send a channel message, optionally in a thread."""
        try:
            response = self.client.chat_postMessage(
                channel=channel_id, text=text, thread_ts=thread_id
            )
            code = _slack_error_code(response)
            if code:
                raise SlackMessageError(code)
        except SlackMessageError as error:
            logger.exception("Slack message failed: %s", error.error_code)
            raise
        except Exception as error:
            error_response = getattr(error, "response", None)
            code = error_response.get("error") if hasattr(error_response, "get") else None
            safe_code = str(code) if code else type(error).__name__
            safe_code = re.sub(r"[^A-Za-z0-9_-]", "", safe_code)[:48] or "slack_error"
            logger.exception("Slack message failed: %s", safe_code)
            raise SlackMessageError(safe_code) from None

    def send_confirmation(self, user_id: str, text: str, update_id: int) -> tuple[str, str]:
        """Send a DM with confirmation buttons and return its coordinates."""
        conversation = self.client.conversations_open(users=user_id)
        channel = str(conversation["channel"]["id"])
        response = self.client.chat_postMessage(channel=channel, text=text, blocks=[
            {"type": "section", "text": {"type": "mrkdwn", "text": text}},
            {"type": "actions", "elements": [
                {"type": "button", "text": {"type": "plain_text", "text": "Yes, update ClickUp"}, "style": "primary", "action_id": "confirm_update", "value": str(update_id)},
                {"type": "button", "text": {"type": "plain_text", "text": "No, let me resend"}, "action_id": "reject_update", "value": str(update_id)},
            ]},
        ])
        return channel, str(response["ts"])

    def replace_message(self, channel_id: str, ts: str, text: str) -> None:
        """Replace confirmation text and remove its buttons."""
        self.client.chat_update(channel=channel_id, ts=ts, text=text, blocks=[])

    def find_user_id_by_email(self, email: str) -> str | None:
        """Look up and cache a Slack user ID by email; return None on failure."""
        key = email.casefold().strip()
        if key not in _user_id_email_cache:
            try:
                user = self.client.users_lookupByEmail(email=email)["user"]
                _user_id_email_cache[key] = user.get("id")
            except Exception as error:
                _log_handler_error(error)
                _user_id_email_cache[key] = None
        return _user_id_email_cache[key]


def send_dm(user_id: str, text: str) -> None:
    """Open a direct conversation and send a message to a user."""
    SlackMessenger().send_dm(user_id, text)


def send_channel_message(
    channel_id: str, text: str, thread_id: str | None = None
) -> None:
    """Send a message to a channel, optionally in a thread."""
    SlackMessenger().send_channel_message(channel_id, text, thread_id)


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


def create_app_with_messenger() -> tuple[App, SlackMessenger]:
    """Create the Slack app and its messaging implementation."""
    validate_slack_config()
    app = App(token=SLACK_BOT_TOKEN)
    messenger = SlackMessenger(app.client)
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
            reply = handle_message(msg, messenger)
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
            reply = handle_message(msg, messenger)
            if reply:
                say(text=reply, thread_ts=thread_id)
        except Exception as error:
            _log_handler_error(error)

    def confirmation_action(ack: Any, body: dict[str, Any], action: dict[str, Any], accepted: bool) -> None:
        """Handle one confirmation button without crashing the Slack app."""
        ack()
        try:
            update_id = int(action.get("value", ""))
            update = get_update(update_id)
            if not update or update.get("status") != "open":
                return
            user_id = str(body.get("user", {}).get("id", ""))
            from db.database import get_followup
            followup = get_followup(int(update["followup_id"]))
            if not followup or followup.get("assignee_slack_id") != user_id:
                return
            update_brain.resolve_confirmation(update_id, accepted, messenger)
        except Exception as error:
            _log_handler_error(error)

    @app.action("confirm_update")
    def confirm_action(ack: Any, body: dict[str, Any], action: dict[str, Any]) -> None:
        confirmation_action(ack, body, action, True)

    @app.action("reject_update")
    def reject_action(ack: Any, body: dict[str, Any], action: dict[str, Any]) -> None:
        confirmation_action(ack, body, action, False)

    return app, messenger


def create_app() -> App:
    """Create the Slack Bolt app and register message handlers."""
    app, _messenger = create_app_with_messenger()
    return app


def start_socket_mode() -> None:
    """Start the Bolt app using Slack Socket Mode."""
    app = create_app()
    SocketModeHandler(app, SLACK_APP_TOKEN).start()
