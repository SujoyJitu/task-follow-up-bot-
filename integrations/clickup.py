"""Small ClickUp API client for task operations."""

from datetime import datetime
from typing import Any

import httpx

from config import CLICKUP_API_TOKEN

BASE_URL = "https://api.clickup.com/api/v2"
TIMEOUT_SECONDS = 15.0


class ClickUpError(Exception):
    """An unsuccessful ClickUp API response."""

    def __init__(self, status_code: int, response_text: str) -> None:
        """Store the HTTP status and response body."""
        self.status_code = status_code
        self.response_text = response_text
        super().__init__(f"ClickUp API error ({status_code}): {response_text}")


def _request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    """Send one authenticated ClickUp request and check its response."""
    response = httpx.request(
        method,
        f"{BASE_URL}{path}",
        headers={"Authorization": CLICKUP_API_TOKEN},
        timeout=TIMEOUT_SECONDS,
        **kwargs,
    )
    if not 200 <= response.status_code < 300:
        raise ClickUpError(response.status_code, response.text)
    return response


def _simplify_task(task: dict[str, Any], list_name: str = "") -> dict[str, Any]:
    """Return only the task fields used by this project."""
    due_date = task.get("due_date")
    if due_date is not None:
        due_date = datetime.fromtimestamp(int(due_date) / 1000).astimezone().isoformat()
    status = task.get("status")
    assignees = [
        {
            "id": assignee.get("id"),
            "username": assignee.get("username"),
            "email": assignee.get("email"),
        }
        for assignee in task.get("assignees", [])
    ]
    return {
        "id": task.get("id"),
        "name": task.get("name"),
        "status": status.get("status") if isinstance(status, dict) else status,
        "due_date": due_date,
        "assignees": assignees,
        "list_name": list_name,
    }


def get_tasks(list_id: str) -> list[dict[str, Any]]:
    """Fetch and simplify all tasks in a ClickUp list."""
    response = _request("GET", f"/list/{list_id}/task")
    payload = response.json()
    list_name = payload.get("list", {}).get("name", "")
    return [_simplify_task(task, list_name or (task.get("list") or {}).get("name", "")) for task in payload.get("tasks", [])]


def get_task(task_id: str) -> dict[str, Any]:
    """Fetch and simplify one ClickUp task."""
    response = _request("GET", f"/task/{task_id}")
    task = response.json()
    return _simplify_task(task, (task.get("list") or {}).get("name", ""))


def add_comment(task_id: str, text: str) -> None:
    """Add a comment to a ClickUp task."""
    _request(
        "POST",
        f"/task/{task_id}/comment",
        json={"comment_text": text},
    )


def update_task(
    task_id: str,
    status: str | None = None,
    due_date: datetime | None = None,
) -> None:
    """Update a task's status and/or due date."""
    payload: dict[str, Any] = {}
    if status is not None:
        payload["status"] = status
    if due_date is not None:
        payload["due_date"] = int(due_date.timestamp() * 1000)
    _request("PUT", f"/task/{task_id}", json=payload)
