"""Route task requests and assignee replies without adapter dependencies."""

import logging
import re
import secrets
from datetime import datetime, timezone

from rapidfuzz import fuzz

from brain import texts
from brain.filter import should_process
from brain.llm import LLMUnavailable, detect_task_query
from brain.messenger import Messenger
from brain.task_matcher import _tasks, find_tasks
from brain.user_lookup import resolve_slack_id
from db.database import (
    create_followup,
    delete_pending_choice,
    get_pending_choice,
    latest_pending_for_slack_user,
    list_pending_followups,
    save_pending_choice,
)
from models.common import CommonMessage
from brain.updates import handle_assignee_reply

logger = logging.getLogger(__name__)


def _basic_matches(text: str) -> list[dict]:
    """Find likely tasks using local fuzzy and word matching."""
    message = text.casefold()
    ranked = []
    for task in _tasks():
        name = str(task.get("name") or "")
        lowered_name = name.casefold()
        score = max(fuzz.partial_ratio(message, lowered_name), fuzz.token_set_ratio(message, lowered_name))
        if score >= 70 or any(word in message for word in lowered_name.split() if len(word) >= 3):
            ranked.append({**task, "score": score})
    ranked.sort(key=lambda task: task["score"], reverse=True)
    return ranked[:5]


def _choice_options(matches: list[dict]) -> list[dict]:
    """Keep only task fields needed to resume a numbered selection."""
    keys = ("id", "name", "status", "due_date", "assignees", "score", "list_name")
    return [{key: task.get(key) for key in keys} for task in matches[:5]]


def _ask_for_update(task: dict, msg: CommonMessage, messenger: Messenger) -> str:
    """Ask task assignees for updates and return a boss-thread summary."""
    task_name = str(task.get("name") or "Untitled task")
    assignees = task.get("assignees") or []
    if not assignees:
        return texts.NO_ASSIGNEE

    asked: list[str] = []
    notices: list[str] = []
    for assignee in assignees:
        name = str(assignee.get("username") or assignee.get("email") or "Assignee")
        email = str(assignee.get("email") or "")
        slack_id = resolve_slack_id(email, messenger) if email else None
        if not slack_id:
            notices.append(texts.SLACK_USER_NOT_FOUND.format(name=name, email=email or "no email"))
            continue
        from db.database import list_followups_for_task_assignee
        awaiting = list_followups_for_task_assignee(str(task.get("id") or ""), slack_id, "awaiting_confirmation")
        if awaiting:
            notices.append(texts.AWAITING_CONFIRMATION.format(name=name))
            continue
        existing = next((item for item in list_pending_followups()
                         if str(item.get("task_id") or "") == str(task.get("id") or "")
                         and item.get("assignee_slack_id") == slack_id), None)
        if existing:
            elapsed = texts.elapsed_text(existing["created_at"], datetime.now(timezone.utc))
            notices.append(texts.still_waiting(
                name, task_name, elapsed, int(existing.get("reminder_count") or 0)
            ))
            continue
        task_id = str(task.get("id") or "")
        try:
            messenger.send_dm(
                slack_id,
                texts.ask_assignee(
                    name, msg.sender_name, task_name, str(task.get("status") or "unknown"),
                    str(task.get("due_date")) if task.get("due_date") else None,
                ),
            )
        except Exception as error:
            error_code = getattr(error, "error_code", None) or type(error).__name__
            error_code = re.sub(r"[^A-Za-z0-9_-]", "", str(error_code))[:48] or "slack_error"
            notices.append(texts.DM_SEND_FAILED.format(name=name, error_code=error_code))
            continue
        logger.info("DM sent to %s for task %s", slack_id, task_id)
        followup_id = create_followup(
            task_id=task_id, task_name=task_name,
            assignee_clickup_id=str(assignee.get("id") or ""), assignee_name=name,
            assignee_email=email, assignee_slack_id=slack_id,
            asked_by_slack_id=msg.sender_id, asked_by_name=msg.sender_name,
            channel_id=msg.chat_id, thread_id=msg.thread_id, status="pending",
        )
        logger.info("followup created id=%s", followup_id)
        asked.append(name)

    messages = list(notices)
    if asked:
        messages.append(texts.asked_in_thread(", ".join(asked), task_name))
    return "\n".join(messages) if messages else texts.NO_ASSIGNEE


def _handle_mention(msg: CommonMessage, messenger: Messenger) -> tuple[str, str]:
    """Handle a Slack mention and return its reply and path label."""
    if msg.text.strip().casefold() == "pending":
        rows = [item for item in list_pending_followups()
                if item.get("asked_by_slack_id") == msg.sender_id]
        now = datetime.now(timezone.utc)
        lines = [
            f"{item.get('assignee_name') or 'Assignee'} - {item.get('task_name') or 'Untitled task'} - "
            f"asked {texts.elapsed_text(item['created_at'], now)}, "
            f"{int(item.get('reminder_count') or 0)} reminders"
            for item in rows
        ]
        return texts.pending_followups(lines), "asked"

    choice_number = re.fullmatch(r"[1-5]", msg.text.strip())
    if choice_number:
        choice = get_pending_choice(msg.chat_id, msg.thread_id, msg.sender_id, 10)
        index = int(choice_number.group()) - 1
        if not choice or index >= len(choice["options"]):
            return texts.NO_OPEN_QUESTION, "no_match"
        task = choice["options"][index]
        delete_pending_choice(choice["id"])
        return _ask_for_update(task, msg, messenger), "asked"

    if not should_process(msg.text):
        return texts.FRIENDLY_HELP, "filtered_out"
    try:
        detected = detect_task_query(msg.text)
    except LLMUnavailable:
        matches = _basic_matches(msg.text)
        if not matches:
            return texts.BUSY_NO_MATCH, "no_match"
        if len(matches) > 1 and matches[0]["score"] - matches[1]["score"] < 15:
            options = _choice_options(matches)
            save_pending_choice(msg.chat_id, msg.thread_id, msg.sender_id, options)
            formatted = "\n".join(f"{i}. {item.get('name', '')}" + (f" [{item.get('list_name')}]" if item.get("list_name") else "") for i, item in enumerate(options, 1))
            return texts.WHICH_TASK.format(options=formatted), "choice_saved"
        return _ask_for_update(matches[0], msg, messenger), "fallback"
    if not detected["is_task_query"]:
        return texts.FRIENDLY_HELP, "llm"
    hint = detected["task_hint"]
    if not isinstance(hint, str) or not hint.strip():
        open_tasks = []
        for task in _tasks():
            status = task.get("status")
            if isinstance(status, dict):
                status = status.get("status")
            if str(status or "").strip().casefold() not in {"closed", "done", "complete"}:
                open_tasks.append(task)
        options = _choice_options(open_tasks[:5])
        if not options:
            return texts.NO_OPEN_TASKS, "no_match"
        save_pending_choice(msg.chat_id, msg.thread_id, msg.sender_id, options)
        formatted = "\n".join(f"{i}. {item.get('name', '')}" + (f" [{item.get('list_name')}]" if item.get("list_name") else "") for i, item in enumerate(options, 1))
        return texts.WHICH_TASK.format(options=formatted), "choice_saved"
    matches = find_tasks(hint, msg.mentioned_user_ids, detected["assignee_hint"])
    if not matches:
        return texts.NO_TASK_MATCH.format(hint=hint.strip()), "no_match"
    if len(matches) > 1 and matches[0]["score"] - matches[1]["score"] < 15:
        options = _choice_options(matches)
        save_pending_choice(msg.chat_id, msg.thread_id, msg.sender_id, options)
        formatted = "\n".join(f"{i}. {item.get('name', '')}" + (f" [{item.get('list_name')}]" if item.get("list_name") else "") for i, item in enumerate(options, 1))
        return texts.WHICH_TASK.format(options=formatted), "choice_saved"
    return _ask_for_update(matches[0], msg, messenger), "asked"


def _handle_dm(msg: CommonMessage, messenger: Messenger) -> tuple[str | None, str]:
    """Record an assignee reply and return its reply and path label."""
    if len(msg.text.strip()) < 3:
        return None, "filtered_out"
    handle_assignee_reply(msg, messenger)
    return None, "asked"


def handle_message(msg: CommonMessage, messenger: Messenger) -> str | None:
    """Handle a mention or direct message using the supplied messenger."""
    path = "filtered_out"
    try:
        if msg.is_mention:
            reply, path = _handle_mention(msg, messenger)
            return reply
        if msg.is_dm:
            reply, path = _handle_dm(msg, messenger)
            return reply
        return None
    except Exception as error:
        path = "no_match"
        reference = secrets.token_hex(3).upper()
        logger.exception("Message handling failed ref=%s (%s)", reference, type(error).__name__)
        return texts.GENERIC_ERROR.format(ref=reference)
    finally:
        logger.info(
            "message platform=%s is_mention=%s is_dm=%s path=%s",
            msg.platform, msg.is_mention, msg.is_dm, path,
        )
