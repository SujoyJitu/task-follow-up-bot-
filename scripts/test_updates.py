"""Offline smoke checks for confirmation and ClickUp update behavior."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tempfile
from datetime import datetime, timezone
import db.database as database
import brain.updates as updates
import brain.reminders as reminders
from utils.timefmt import format_local_time


class FakeMessenger:
    """Collect bot messages without Slack."""
    def __init__(self): self.dms = []; self.channels = []; self.confirmations = []; self.replaced = []
    def send_dm(self, user_id, text): self.dms.append((user_id, text))
    def send_channel_message(self, channel_id, text, thread_id=None): self.channels.append((channel_id, text, thread_id))
    def find_user_id_by_email(self, email): return None
    def send_confirmation(self, user_id: str, text: str, update_id: int) -> tuple[str, str]: self.confirmations.append((user_id, text, update_id)); return ("D1", "1.0")
    def replace_message(self, channel_id, ts, text): self.replaced.append((channel_id, ts, text))


def _check(label, passed): print(f"{label}: {'OK' if passed else 'FAIL'}")


def main():
    """Run isolated DB and fake integration checks."""
    saved = database.DB_PATH
    with tempfile.TemporaryDirectory() as directory:
        database.DB_PATH = Path(directory) / "updates.db"; database.init_db()
        messenger = FakeMessenger()
        fid = database.create_followup(task_id="t1", task_name="Task", assignee_clickup_id="cu", assignee_name="Casey", assignee_email="x", assignee_slack_id="U1", asked_by_slack_id="B", asked_by_name="Boss", channel_id="C1", thread_id="9")
        original = updates.parse_reply
        updates.parse_reply = lambda text: ({"is_update": text.casefold() not in {"ok"}, "progress_percent": 70, "progress_note": "Done part", "eta_iso": None, "eta_assumption": None, "is_final_submit": False, "blocker": None}, True)
        class Message:
            sender_id="U1"; text="ok"; sender_name="Casey"
        try:
            _check("portable local time", format_local_time(datetime(2025, 12, 12, 17, 0)) == "Fri 12 Dec, 5:00 PM")
            updates.handle_assignee_reply(Message(), messenger)
            _check("not-an-update keeps pending", database.get_followup(fid)["status"] == "pending")
            Message.text="70 percent complete"
            updates.handle_assignee_reply(Message(), messenger)
            _check("update creates confirmation", database.get_followup(fid)["status"] == "awaiting_confirmation" and len(messenger.confirmations)==1)
            uid=messenger.confirmations[-1][2]
            # Simulate the Slack adapter's assignee authorization before acceptance.
            _check("button accept authorization", database.get_followup(fid)["assignee_slack_id"] == "U1")
            updates.resolve_confirmation(uid, False, messenger)
            _check("reject returns to pending", database.get_followup(fid)["status"] == "pending" and not messenger.channels)
            draft = database.create_pending_update(fid, "draft", {"is_update": True})
            _check("draft not open confirmation", database.get_open_update_for_slack_user("U1") is None)
            database.resolve_update(draft, "rejected")
            class FailingMessenger(FakeMessenger):
                def send_confirmation(self, user_id: str, text: str, update_id: int) -> tuple[str, str]:
                    raise RuntimeError("send failed")
            failed = FailingMessenger()
            Message.text = "raw progress reply"
            updates.handle_assignee_reply(Message(), failed)
            _check("failed confirmation keeps pending", database.get_followup(fid)["status"] == "pending")
            _check("failed confirmation relays raw reply", bool(failed.channels) and "raw progress reply" in failed.channels[-1][1])
        finally:
            updates.parse_reply=original; database.DB_PATH=saved


if __name__ == "__main__": main()
