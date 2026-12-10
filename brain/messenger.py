"""Messaging interface used by the brain without adapter dependencies."""

from typing import Protocol


class Messenger(Protocol):
    """Send messages and resolve Slack users by email."""

    def send_dm(self, user_id: str, text: str) -> None: ...

    def send_channel_message(
        self, channel_id: str, text: str, thread_id: str | None = None
    ) -> None: ...

    def find_user_id_by_email(self, email: str) -> str | None: ...
