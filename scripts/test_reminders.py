"""Test reminder timing with a temporary SQLite database and fake messenger."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone

import db.database as database
import brain.reminders as reminders


class FakeMessenger:
    """Record messages without using Slack or the network."""

    def __init__(self) -> None:
        self.dms: list[tuple[str, str]] = []
        self.channels: list[tuple[str, str, str | None]] = []

    def send_dm(self, user_id: str, text: str) -> None:
        self.dms.append((user_id, text))

    def send_channel_message(
        self, channel_id: str, text: str, thread_id: str | None = None
    ) -> None:
        self.channels.append((channel_id, text, thread_id))

    def find_user_id_by_email(self, email: str) -> str | None:
        return None


def _use_database(directory: str, name: str) -> None:
    """Switch reminder persistence to a clean temporary database."""
    database.DB_PATH = Path(directory) / f"{name}.db"
    database.init_db()


def _create_followup(created_at: datetime, status: str = "pending") -> int:
    """Create one test follow-up at a controlled timestamp."""
    followup_id = database.create_followup(
        task_id="task-1", task_name="Sample task", assignee_clickup_id="cu-1",
        assignee_name="Casey", assignee_email="casey@example.com",
        assignee_slack_id="U_CASEY", asked_by_slack_id="U_BOSS",
        asked_by_name="Morgan", channel_id="C_TEAM", thread_id="123.456",
        status=status,
    )
    with sqlite3.connect(database.DB_PATH) as connection:
        connection.execute(
            "UPDATE followups SET created_at = ? WHERE id = ?",
            (created_at.isoformat(), followup_id),
        )
    return followup_id


def _status(followup_id: int) -> str:
    """Read a follow-up status for assertions."""
    with sqlite3.connect(database.DB_PATH) as connection:
        row = connection.execute(
            "SELECT status FROM followups WHERE id = ?", (followup_id,)
        ).fetchone()
    return str(row[0])


def _check(label: str, passed: bool) -> None:
    """Print one plain ASCII test result."""
    print(f"{label}: {'OK' if passed else 'FAIL'}")


def main() -> None:
    """Exercise reminder, escalation, replied, and quiet-hour behavior."""
    saved_db_path = database.DB_PATH
    saved_quiet_start = reminders.QUIET_HOURS_START
    saved_quiet_end = reminders.QUIET_HOURS_END
    try:
        with tempfile.TemporaryDirectory() as directory:
            reminders.QUIET_HOURS_START = 10
            reminders.QUIET_HOURS_END = 10
            _use_database(directory, "timing")
            messenger = FakeMessenger()
            start = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
            followup_id = _create_followup(start)

            before = reminders.process_due_followups(
                start + timedelta(minutes=reminders.REMINDER_INTERVALS_MINUTES[0] - 1),
                messenger,
            )
            _check("nothing before first interval", before["reminded"] == 0 and not messenger.dms)

            first_time = start + timedelta(minutes=reminders.REMINDER_INTERVALS_MINUTES[0])
            first = reminders.process_due_followups(first_time, messenger)
            _check("reminder 1 timing", first["reminded"] == 1 and len(messenger.dms) == 1)

            second_due = first_time + timedelta(minutes=reminders.REMINDER_INTERVALS_MINUTES[1])
            early_second = reminders.process_due_followups(second_due - timedelta(minutes=1), messenger)
            second = reminders.process_due_followups(second_due, messenger)
            _check(
                "reminder 2 timing",
                early_second["reminded"] == 0 and second["reminded"] == 1 and len(messenger.dms) == 2,
            )

            third_due = second_due + timedelta(minutes=reminders.REMINDER_INTERVALS_MINUTES[2])
            third = reminders.process_due_followups(third_due, messenger)
            _check("reminder 3 timing", third["reminded"] == 1 and len(messenger.dms) == 3)

            escalation_due = third_due + timedelta(minutes=reminders.ESCALATION_WAIT_MINUTES)
            escalation = reminders.process_due_followups(escalation_due, messenger)
            _check(
                "escalation timing and status",
                escalation["escalated"] == 1
                and _status(followup_id) == "escalated"
                and len(messenger.channels) == 1
                and "3 reminders" in messenger.channels[0][1],
            )
            after_escalation = reminders.process_due_followups(
                escalation_due + timedelta(days=1), messenger
            )
            _check(
                "no reminders after escalation",
                after_escalation["reminded"] == 0 and len(messenger.dms) == 3,
            )

            _use_database(directory, "single_tick")
            messenger = FakeMessenger()
            single_id = _create_followup(start)
            overdue = reminders.process_due_followups(start + timedelta(days=10), messenger)
            with sqlite3.connect(database.DB_PATH) as connection:
                row = connection.execute(
                    "SELECT reminder_count FROM followups WHERE id = ?", (single_id,)
                ).fetchone()
            _check(
                "at most one reminder per call",
                overdue["reminded"] == 1 and row[0] == 1 and len(messenger.dms) == 1,
            )

            _use_database(directory, "replied")
            messenger = FakeMessenger()
            _create_followup(start, status="replied")
            replied = reminders.process_due_followups(start + timedelta(days=10), messenger)
            _check("replied followup is ignored", replied["reminded"] == 0 and not messenger.dms)

            _use_database(directory, "quiet_hours")
            messenger = FakeMessenger()
            quiet_id = _create_followup(datetime(2025, 1, 1, 15, tzinfo=timezone.utc))
            reminders.QUIET_HOURS_START = 22
            reminders.QUIET_HOURS_END = 8
            in_quiet = reminders.process_due_followups(
                datetime(2025, 1, 1, 17, 30, tzinfo=timezone.utc), messenger
            )
            after_quiet = reminders.process_due_followups(
                datetime(2025, 1, 2, 2, 0, tzinfo=timezone.utc), messenger
            )
            _check(
                "quiet hours defer then send",
                in_quiet["skipped_quiet"] is True
                and in_quiet["reminded"] == 0
                and after_quiet["reminded"] == 1
                and _status(quiet_id) == "pending"
                and len(messenger.dms) == 1,
            )
    finally:
        database.DB_PATH = saved_db_path
        reminders.QUIET_HOURS_START = saved_quiet_start
        reminders.QUIET_HOURS_END = saved_quiet_end


if __name__ == "__main__":
    main()
