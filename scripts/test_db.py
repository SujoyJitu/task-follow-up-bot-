"""Exercise follow-up persistence using an isolated temporary database."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tempfile

from db.database import (
    add_reply,
    create_followup,
    init_db,
    latest_pending_for_slack_user,
    mark_replied,
)


def main() -> None:
    """Run a small database smoke check and print each result."""
    with tempfile.TemporaryDirectory() as directory:
        database_path = Path(directory) / "followups.db"
        init_db(database_path)
        print("init_db: OK" if database_path.exists() else "init_db: FAIL")

        followup_id = create_followup(
            task_id="task-1", task_name="Example task", assignee_clickup_id="cu-1",
            assignee_name="Example User", assignee_email="someone@example.com",
            assignee_slack_id="U_FAKE_EXAMPLE", asked_by_slack_id="U_BOSS_EXAMPLE",
            asked_by_name="Example Boss", channel_id="C_FAKE_EXAMPLE",
            thread_id="123.456", db_path=database_path,
        )
        found = latest_pending_for_slack_user("U_FAKE_EXAMPLE", database_path)
        print("create and lookup: OK" if found and found["id"] == followup_id else "create and lookup: FAIL")

        reply_id = add_reply(followup_id, "Halfway done", database_path)
        print("add reply: OK" if reply_id > 0 else "add reply: FAIL")
        mark_replied(followup_id, database_path)
        pending = latest_pending_for_slack_user("U_FAKE_EXAMPLE", database_path)
        print("mark replied: OK" if pending is None else "mark replied: FAIL")


if __name__ == "__main__":
    main()
