"""Common message representation for platform adapters."""

from dataclasses import dataclass, field


@dataclass
class CommonMessage:
    """A normalized message received from a chat platform."""

    platform: str
    chat_id: str
    sender_id: str
    sender_name: str
    text: str
    timestamp: str
    is_mention: bool
    is_dm: bool
    thread_id: str | None
    mentioned_user_ids: list[str] = field(default_factory=list)
