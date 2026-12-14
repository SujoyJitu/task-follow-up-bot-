"""Create and prune SQLite database backups."""

import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "followups.db"
BACKUP_DIR = ROOT / "data" / "backups"


def backup_database(source: Path = DB_PATH, backup_dir: Path = BACKUP_DIR) -> Path | None:
    """Copy the database using SQLite's consistent backup API and retain 14 copies."""
    if not source.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"followups-{datetime.now().strftime('%Y%m%d-%H%M')}.db"
    with sqlite3.connect(source) as source_connection, sqlite3.connect(target) as target_connection:
        source_connection.backup(target_connection)
    backups = sorted(backup_dir.glob("followups-*.db"), key=lambda path: path.stat().st_mtime, reverse=True)
    for old_path in backups[14:]:
        old_path.unlink()
    return target


if __name__ == "__main__":
    backup_database()
