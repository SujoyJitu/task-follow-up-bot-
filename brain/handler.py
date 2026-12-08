"""Placeholder message handler."""

from models.common import CommonMessage


def handle_message(msg: CommonMessage) -> None:
    """Print a concise summary of a normalized message."""
    print(
        f"{msg.platform}, {msg.sender_name}, {msg.is_mention}, "
        f"{msg.is_dm}, {msg.text}"
    )
