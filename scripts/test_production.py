"""No-network checks for production helpers."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import sqlite3
import tempfile

from production import AlertRateLimiter, acquire_lock, parse_list_ids
from scripts.backup_db import backup_database


def main() -> None:
    """Run isolated production helper checks."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "source.db"
        with sqlite3.connect(source) as connection:
            connection.execute("CREATE TABLE sample (value TEXT)")
            connection.execute("INSERT INTO sample VALUES (?)", ("ok",))
        backup_dir = root / "backups"
        backup_dir.mkdir()
        for index in range(15):
            (backup_dir / f"followups-20200101-{index:04d}.db").touch()
        backup_database(source, backup_dir)
        assert len(list(backup_dir.glob("followups-*.db"))) == 14
        lock = root / "bot.lock"
        assert acquire_lock(lock)
        assert not acquire_lock(lock)
        lock.write_text("999999999", encoding="ascii")
        assert acquire_lock(lock)

    current_time = [0.0]
    limiter = AlertRateLimiter(clock=lambda: current_time[0])
    sent: list[bool] = []
    assert limiter.run(lambda: sent.append(True))
    assert not limiter.run(lambda: sent.append(True))
    current_time[0] = 601.0
    assert limiter.run(lambda: sent.append(True))
    assert len(sent) == 2
    assert parse_list_ids(" a, b, a ") == ("a", "b")
    assert parse_list_ids("", "legacy") == ("legacy",)
    print("backup retention: OK")
    print("instance lock: OK")
    print("alert rate limit: OK")
    print("multi-list config: OK")


if __name__ == "__main__":
    main()
