"""Route chat messages through task detection and matching."""

import logging

from rapidfuzz import fuzz

from brain.filter import should_process
from brain.llm import LLMUnavailable, detect_task_query
from brain.task_matcher import _tasks, find_tasks
from models.common import CommonMessage

logger = logging.getLogger(__name__)
FRIENDLY = "I can help with task progress. Try: @bot how is the landing page task going?"
BUSY_NO_MATCH = "AI is busy right now and I could not find a matching task. Please try again in a minute."


def _format_matches(matches: list[dict], prefix: str = "") -> str:
    """Format one or several matching tasks for chat."""
    if not matches:
        return ""
    if len(matches) == 1 or (
        len(matches) > 1 and matches[0]["score"] - matches[1]["score"] >= 15
    ):
        task = matches[0]
        assignees = task.get("assignees") or []
        names = ", ".join(
            str(person.get("username") or person.get("email") or "unknown")
            for person in assignees
        ) or "none"
        due = task.get("due_date") or "none"
        return (
            f"{prefix}I understood: {task.get('name', '')} (assigned to {names}). "
            f"Status: {task.get('status') or 'unknown'}. Due: {due}. "
            "Next step: I will ask the assignee for an update (not enabled yet)."
        )
    items = "\n".join(
        f"{index}. {task.get('name', '')}" for index, task in enumerate(matches[:5], 1)
    )
    return f"{prefix}Which task do you mean?\n{items}"


def _basic_matches(text: str) -> list[dict]:
    """Find likely tasks using local fuzzy and word matching."""
    message = text.casefold()
    ranked = []
    for task in _tasks():
        name = str(task.get("name") or "")
        lowered_name = name.casefold()
        score = max(
            fuzz.partial_ratio(message, lowered_name),
            fuzz.token_set_ratio(message, lowered_name),
        )
        words = [word for word in lowered_name.split() if len(word) >= 3]
        word_match = any(word in message for word in words)
        if score >= 70 or word_match:
            ranked.append({**task, "score": score})
    ranked.sort(key=lambda task: task["score"], reverse=True)
    return ranked[:5]


def handle_message_with_source(msg: CommonMessage) -> tuple[str | None, str]:
    """Return the reply and whether AI or basic matching handled it."""
    try:
        if not msg.is_mention and not msg.is_dm:
            return None, "none"
        if not should_process(msg.text):
            return (FRIENDLY if msg.is_mention else None), "none"
        try:
            detected = detect_task_query(msg.text)
        except LLMUnavailable:
            matches = _basic_matches(msg.text.lower())
            if not matches:
                return BUSY_NO_MATCH, "fallback"
            return _format_matches(matches, "(AI is busy, I used basic matching) "), "fallback"
        if not detected["is_task_query"]:
            return FRIENDLY, "ai"
        matches = find_tasks(
            detected["task_hint"], msg.mentioned_user_ids, detected["assignee_hint"]
        )
        if not matches:
            hint = detected["task_hint"] or ""
            return f"I could not find a task like '{hint}' in the list.", "ai"
        return _format_matches(matches), "ai"
    except Exception as error:
        logger.error("Message handling failed (%s)", type(error).__name__)
        return "Sorry, something went wrong.", "error"


def handle_message(msg: CommonMessage) -> str | None:
    """Return the response for a mention or direct message."""
    reply, _source = handle_message_with_source(msg)
    return reply
