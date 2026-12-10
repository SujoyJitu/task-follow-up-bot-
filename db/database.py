"""SQLite storage for follow-ups, replies, and task choices."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "followups.db"


def _timestamp() -> str:
    """Return the current UTC timestamp in ISO format."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open and close one SQLite connection, committing successful writes."""
    path = Path(db_path) if db_path is not None else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Create the database tables if they do not exist."""
    with _connection(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS followups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT, task_name TEXT,
                assignee_clickup_id TEXT, assignee_name TEXT, assignee_email TEXT,
                assignee_slack_id TEXT,
                asked_by_slack_id TEXT, asked_by_name TEXT,
                channel_id TEXT, thread_id TEXT,
                status TEXT,
                reminder_count INTEGER DEFAULT 0,
                last_reminder_at TEXT,
                created_at TEXT, replied_at TEXT
            );
            CREATE TABLE IF NOT EXISTS replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                followup_id INTEGER, raw_text TEXT, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS pending_choices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT, thread_id TEXT, asked_by_slack_id TEXT,
                options_json TEXT, created_at TEXT
            );
            """
        )


def create_followup(
    *, task_id: str, task_name: str, assignee_clickup_id: str | None,
    assignee_name: str, assignee_email: str, assignee_slack_id: str,
    asked_by_slack_id: str, asked_by_name: str, channel_id: str, thread_id: str | None,
    status: str = "pending", db_path: str | Path | None = None,
) -> int:
    """Insert a pending request and return its ID."""
    with _connection(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO followups (
                task_id, task_name, assignee_clickup_id, assignee_name, assignee_email,
                assignee_slack_id, asked_by_slack_id, asked_by_name, channel_id,
                thread_id, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (task_id, task_name, assignee_clickup_id, assignee_name, assignee_email,
             assignee_slack_id, asked_by_slack_id, asked_by_name, channel_id,
             thread_id, status, _timestamp()),
        )
        return int(cursor.lastrowid)


def find_recent_pending(
    task_id: str, assignee_slack_id: str, within_minutes: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Find a matching pending request created within the time window."""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=within_minutes)).isoformat()
    with _connection(db_path) as connection:
        row = connection.execute(
            """SELECT * FROM followups WHERE task_id = ? AND assignee_slack_id = ?
               AND status = 'pending' AND created_at >= ? ORDER BY created_at DESC LIMIT 1""",
            (task_id, assignee_slack_id, cutoff),
        ).fetchone()
        return dict(row) if row else None


def latest_pending_for_slack_user(
    slack_id: str, db_path: str | Path | None = None
) -> dict[str, Any] | None:
    """Return the newest pending request assigned to a Slack user."""
    with _connection(db_path) as connection:
        row = connection.execute(
            """SELECT * FROM followups WHERE assignee_slack_id = ? AND status = 'pending'
               ORDER BY created_at DESC, id DESC LIMIT 1""",
            (slack_id,),
        ).fetchone()
        return dict(row) if row else None


def list_pending_followups(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all pending follow-ups, oldest first."""
    with _connection(db_path) as connection:
        rows = connection.execute(
            "SELECT * FROM followups WHERE status = 'pending' ORDER BY created_at, id"
        ).fetchall()
        return [dict(row) for row in rows]


def mark_reminded(
    followup_id: int, when_iso: str, db_path: str | Path | None = None
) -> None:
    """Increment the reminder count and store the contact time."""
    with _connection(db_path) as connection:
        connection.execute(
            """UPDATE followups SET reminder_count = reminder_count + 1,
               last_reminder_at = ? WHERE id = ? AND status = 'pending'""",
            (when_iso, followup_id),
        )


def mark_escalated(followup_id: int, db_path: str | Path | None = None) -> None:
    """Mark a pending follow-up escalated."""
    with _connection(db_path) as connection:
        connection.execute(
            "UPDATE followups SET status = 'escalated' WHERE id = ? AND status = 'pending'",
            (followup_id,),
        )


def count_pending_for_asker(
    asked_by_slack_id: str, db_path: str | Path | None = None
) -> int:
    """Count pending follow-ups opened by one Slack user."""
    with _connection(db_path) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM followups WHERE asked_by_slack_id = ? AND status = 'pending'",
            (asked_by_slack_id,),
        ).fetchone()
        return int(row["total"])


def mark_replied(followup_id: int, db_path: str | Path | None = None) -> None:
    """Mark a follow-up replied and record its reply time."""
    with _connection(db_path) as connection:
        connection.execute(
            "UPDATE followups SET status = 'replied', replied_at = ? WHERE id = ?",
            (_timestamp(), followup_id),
        )


def add_reply(followup_id: int, text: str, db_path: str | Path | None = None) -> int:
    """Store raw reply text and return its row ID."""
    with _connection(db_path) as connection:
        cursor = connection.execute(
            "INSERT INTO replies (followup_id, raw_text, created_at) VALUES (?, ?, ?)",
            (followup_id, text, _timestamp()),
        )
        return int(cursor.lastrowid)


def save_pending_choice(
    chat_id: str, thread_id: str | None, asked_by_slack_id: str,
    options: list[dict[str, Any]], db_path: str | Path | None = None,
) -> int:
    """Save simplified task options for a short-lived question."""
    with _connection(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO pending_choices
               (chat_id, thread_id, asked_by_slack_id, options_json, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (chat_id, thread_id, asked_by_slack_id, json.dumps(options), _timestamp()),
        )
        return int(cursor.lastrowid)


def get_pending_choice(
    chat_id: str, thread_id: str | None, asked_by_slack_id: str,
    within_minutes: int = 10, db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Find a recent choice for this chat, thread, and user."""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=within_minutes)).isoformat()
    with _connection(db_path) as connection:
        row = connection.execute(
            """SELECT * FROM pending_choices WHERE chat_id = ? AND thread_id IS ?
               AND asked_by_slack_id = ? AND created_at >= ?
               ORDER BY created_at DESC, id DESC LIMIT 1""",
            (chat_id, thread_id, asked_by_slack_id, cutoff),
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["options"] = json.loads(result["options_json"])
        return result


def delete_pending_choice(choice_id: int, db_path: str | Path | None = None) -> None:
    """Delete a consumed task choice."""
    with _connection(db_path) as connection:
        connection.execute("DELETE FROM pending_choices WHERE id = ?", (choice_id,))
