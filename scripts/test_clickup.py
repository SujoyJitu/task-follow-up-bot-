"""Run a small interactive smoke test against ClickUp."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime, timedelta

from config import CLICKUP_LIST_ID
from integrations.clickup import add_comment, get_tasks, update_task


def main() -> None:
    """List tasks, then comment on and reschedule a selected task."""
    try:
        tasks = get_tasks(CLICKUP_LIST_ID)
        print("Tasks:")
        for task in tasks:
            print(
                f"{task['id']} | {task['name']} | {task['status']} | "
                f"{task['assignees']}"
            )
        print("Task listing succeeded.")
    except Exception as error:
        print(f"Task listing failed: {error}")

    task_id = input("Enter the task id to test on: ").strip()
    try:
        add_comment(task_id, "Test comment from bot")
        print("Comment step succeeded.")
    except Exception as error:
        print(f"Comment step failed: {error}")

    tomorrow_at_five = (datetime.now() + timedelta(days=1)).replace(
        hour=17, minute=0, second=0, microsecond=0
    )
    try:
        update_task(
            task_id,
            due_date=tomorrow_at_five,
        )
        print("Due date step succeeded.")
    except Exception as error:
        print(f"Due date step failed: {error}")


if __name__ == "__main__":
    main()
