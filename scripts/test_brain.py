"""Run sample messages through the task brain without connecting to Slack."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from brain.handler import handle_message_with_source
from models.common import CommonMessage

SAMPLES = [
    "landing page er kaj kotodur?",
    "Logo design update dao",
    "what is the status of landing page?",
    "ajke lunch e ki khaba?",
    "bhai logo ta kobe submit korba?",
]


def main() -> None:
    for index, text in enumerate(SAMPLES):
        message = CommonMessage(
            platform="test", chat_id="local", sender_id="user", sender_name="Tester",
            text=text, timestamp=str(index), is_mention=True, is_dm=False,
            thread_id=None, mentioned_user_ids=[],
        )
        print(f"Message: {text}")
        reply, source = handle_message_with_source(message)
        print(f"Reply: {reply}")
        print(f"Used: {source}")


if __name__ == "__main__":
    main()
