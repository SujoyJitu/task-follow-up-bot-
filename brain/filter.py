"""Simple keyword gate for task related chat messages."""

KEYWORDS = [
    "task", "progress", "update", "status", "deadline", "submit", "done",
    "kotodur", "kotto", "kaj", "kaaj", "hoyeche", "hoise", "shesh",
    "ready", "eta", "report", "review", "finish",
]


def should_process(text: str) -> bool:
    """Return whether text contains a configured task keyword."""
    lowered = text.lower()
    return any(keyword in lowered for keyword in KEYWORDS)
