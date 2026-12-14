"""Find likely ClickUp tasks for a detected task reference."""

import time
from typing import Any

from rapidfuzz import fuzz

from config import CLICKUP_EFFECTIVE_LIST_IDS
from integrations.clickup import get_tasks

_CACHE_SECONDS = 60.0
_cached_tasks: list[dict[str, Any]] = []
_cache_time = 0.0


def _tasks() -> list[dict[str, Any]]:
    global _cached_tasks, _cache_time
    now = time.monotonic()
    if now - _cache_time >= _CACHE_SECONDS:
        _cached_tasks = [task for list_id in CLICKUP_EFFECTIVE_LIST_IDS for task in get_tasks(list_id)]
        _cache_time = now
    return _cached_tasks


def find_tasks(
    task_hint: str | None, assignee_user_ids: list[str], assignee_hint: str | None
) -> list[dict[str, Any]]:
    """Return up to five fuzzy task matches, optionally filtered by assignee."""
    if not task_hint:
        return []
    ranked = []
    for task in _tasks():
        score = fuzz.token_set_ratio(task_hint.casefold(), str(task.get("name") or "").casefold())
        if score >= 70:
            ranked.append({**task, "score": score})
    ranked.sort(key=lambda task: task["score"], reverse=True)
    ranked = ranked[:5]
    unfiltered = ranked

    if assignee_hint:
        hint = assignee_hint.casefold()
        filtered = [task for task in ranked if any(
            hint in (str(person.get("username") or "") + " " + str(person.get("email") or "")).casefold()
            for person in task.get("assignees", [])
        )]
        if filtered:
            ranked = filtered
    return ranked or unfiltered
