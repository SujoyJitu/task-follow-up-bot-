"""Parse, confirm, and apply assignee updates."""

import json
import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from brain import texts
from brain.llm import LLMUnavailable, parse_update
from brain.update_parser import parse_update_fallback
from config import (CLICKUP_IN_PROGRESS_STATUS, CLICKUP_SET_DUE_DATE_FROM_ETA,
                    CLICKUP_SUBMITTED_STATUS, CONFIRM_EXPIRE_MINUTES, TIMEZONE, TIMEZONE_ZONE)
from db.database import (add_reply, create_pending_update, get_followup, get_update,
                         get_open_update_for_slack_user, latest_pending_for_slack_user,
                         list_open_updates_older_than, mark_replied, resolve_update,
                         set_followup_status, set_update_message, set_update_status,
                         reject_stale_drafts)
from integrations import clickup
from models.common import CommonMessage
from utils.timefmt import format_local_time

logger = logging.getLogger(__name__)


def parse_reply(text: str) -> tuple[dict[str, Any], bool]:
    """Try Gemini first, then use the basic parser."""
    try:
        return parse_update(text, datetime.now(TIMEZONE_ZONE).isoformat(), TIMEZONE), True
    except LLMUnavailable:
        return parse_update_fallback(text), False


def _pretty(parsed: dict[str, Any]) -> str:
    """Build a readable confirmation summary."""
    parts = []
    if parsed.get("progress_percent") is not None: parts.append(f"Progress: {parsed['progress_percent']}%")
    if parsed.get("progress_note"): parts.append(str(parsed["progress_note"]))
    if parsed.get("eta_iso"):
        eta = datetime.fromisoformat(parsed["eta_iso"]).astimezone(TIMEZONE_ZONE)
        parts.append("Expected submit: " + format_local_time(eta))
    if parsed.get("blocker"): parts.append("Blocker: " + str(parsed["blocker"]))
    if parsed.get("eta_assumption"): parts.append("Time note: " + str(parsed["eta_assumption"]))
    return "\n".join(parts)


def handle_assignee_reply(msg: CommonMessage, messenger: Any) -> None:
    """Interpret a DM as confirmation or a new progress update."""
    text = msg.text.strip()
    opened = get_open_update_for_slack_user(msg.sender_id)
    if opened:
        word = text.casefold().strip(".! ")
        if word in {"yes", "y", "ha", "haa", "hya", "thik ache", "ok", "confirm"}:
            resolve_confirmation(int(opened["id"]), True, messenger); return
        if word in {"no", "na", "nah", "cancel"}:
            resolve_confirmation(int(opened["id"]), False, messenger); return
        resolve_confirmation(int(opened["id"]), False, messenger)
    followup = latest_pending_for_slack_user(msg.sender_id)
    if not followup:
        messenger.send_dm(msg.sender_id, texts.NO_PENDING_FOLLOWUP); return
    add_reply(int(followup["id"]), text)
    parsed, used_llm = parse_reply(text)
    if not parsed.get("is_update"):
        messenger.send_dm(msg.sender_id, texts.UPDATE_PROMPT); return
    if not used_llm: parsed["ai_busy"] = True
    update_id = create_pending_update(int(followup["id"]), text, parsed)
    try:
        content = _pretty(parsed)
        if not used_llm: content += "\n(AI was busy, I read this with basic rules)"
        channel, ts = messenger.send_confirmation(msg.sender_id, texts.CONFIRM_BODY.format(summary=content), update_id)
        set_update_message(update_id, channel, ts)
        set_update_status(update_id, "open")
        set_followup_status(int(followup["id"]), "awaiting_confirmation")
    except Exception:
        logger.exception("Could not prepare update confirmation")
        resolve_update(update_id, "rejected")
        set_followup_status(int(followup["id"]), "pending")
        messenger.send_dm(msg.sender_id, f"I could not prepare a confirmation. I sent your message to {followup['asked_by_name']} as it is.")
        messenger.send_channel_message(followup["channel_id"], f'{followup["assignee_name"]} replied about \'{followup["task_name"]}\': "{text}". ClickUp was not updated (confirmation failed).', followup.get("thread_id"))


def resolve_confirmation(update_id: int, accepted: bool, messenger: Any) -> None:
    """Apply or reject a stored update after validating its open state."""
    update = get_update(update_id)
    if not update or update.get("status") != "open": return
    followup = get_followup(int(update["followup_id"]))
    if not followup: return
    if not accepted:
        resolve_update(update_id, "rejected"); set_followup_status(int(followup["id"]), "pending")
        messenger.replace_message(update["dm_channel_id"], update["message_ts"], texts.CONFIRM_REJECTED); return
    parsed = update["parsed"]
    original = update["raw_text"][:500]
    pieces = [f"Update from {followup['assignee_name']} (via Task Follow-up Bot):"]
    if parsed.get("progress_percent") is not None: pieces.append(f"Progress: {parsed['progress_percent']}%.")
    if parsed.get("progress_note"): pieces.append(str(parsed["progress_note"]) + ".")
    if parsed.get("eta_iso"): pieces.append("Expected submit: " + format_local_time(datetime.fromisoformat(parsed["eta_iso"]).astimezone(TIMEZONE_ZONE)) + ".")
    if parsed.get("blocker"): pieces.append("Blocker: " + str(parsed["blocker"]) + ".")
    pieces.append(f'Original message: "{original}"')
    try: clickup.add_comment(str(followup["task_id"]), " ".join(pieces))
    except Exception as error:
        logger.exception("ClickUp comment failed (%s)", type(error).__name__)
        messenger.send_dm(str(followup["assignee_slack_id"]), texts.CLICKUP_FAILED)
        return
    optional = []
    def attempt(label: str, **kwargs: Any) -> None:
        try: clickup.update_task(str(followup["task_id"]), **kwargs); optional.append(label)
        except Exception as error:
            logger.exception("Optional ClickUp update failed (%s)", type(error).__name__)
            optional.append(f"{label} failed ({type(error).__name__})")
    try:
        task = clickup.get_task(str(followup["task_id"]))
        status = str(task.get("status") or "")
        if CLICKUP_IN_PROGRESS_STATUS and (status.casefold() == "to do" or (parsed.get("progress_percent") or 0) > 0): attempt("status set to " + CLICKUP_IN_PROGRESS_STATUS, status=CLICKUP_IN_PROGRESS_STATUS)
    except Exception as error:
        logger.exception("Could not read ClickUp task status (%s)", type(error).__name__)
        optional.append("status not changed (" + type(error).__name__ + ")")
    if parsed.get("is_final_submit") and CLICKUP_SUBMITTED_STATUS: attempt("status set to " + CLICKUP_SUBMITTED_STATUS, status=CLICKUP_SUBMITTED_STATUS)
    if CLICKUP_SET_DUE_DATE_FROM_ETA and parsed.get("eta_iso"):
        try: attempt("due date set", due_date=datetime.fromisoformat(parsed["eta_iso"]))
        except Exception as error:
            logger.exception("Could not set ClickUp due date (%s)", type(error).__name__)
            optional.append("due date not changed (" + type(error).__name__ + ")")
    resolve_update(update_id, "confirmed"); set_followup_status(int(followup["id"]), "done"); mark_replied(int(followup["id"]))
    messenger.replace_message(update["dm_channel_id"], update["message_ts"], texts.CONFIRM_DONE)
    p = f"{parsed['progress_percent']}%" if parsed.get("progress_percent") is not None else "progress update"
    eta = format_local_time(datetime.fromisoformat(parsed["eta_iso"]).astimezone(TIMEZONE_ZONE)) if parsed.get("eta_iso") else "no ETA provided"
    line = " ".join(optional)
    messenger.send_channel_message(followup["channel_id"], texts.BOSS_UPDATED.format(name=followup["assignee_name"], task=followup["task_name"], progress=p, eta=eta, optional=line), followup.get("thread_id"))


def expire_stale_updates(now: datetime, messenger: Any) -> None:
    """Expire old confirmations and relay the unconfirmed reply."""
    reject_stale_drafts()
    for update in list_open_updates_older_than(CONFIRM_EXPIRE_MINUTES):
        followup = get_followup(int(update["followup_id"]))
        if not followup: continue
        resolve_update(int(update["id"]), "expired"); set_followup_status(int(followup["id"]), "replied")
        try: messenger.replace_message(update["dm_channel_id"], update["message_ts"], texts.CONFIRM_EXPIRED)
        except Exception as error: logger.exception("Confirmation replace failed (%s)", type(error).__name__)
        messenger.send_channel_message(followup["channel_id"], texts.BOSS_UNCONFIRMED.format(name=followup["assignee_name"], task=followup["task_name"], raw=update["raw_text"]), followup.get("thread_id"))
