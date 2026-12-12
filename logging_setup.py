"""Redact credentials and unsafe exception details from log records."""

import logging
import os
import re
import traceback


_PATTERNS = re.compile(r"xoxb-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|pk_[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]+")


class SecretRedactionFilter(logging.Filter):
    """Redact known token formats and configured credentials from records."""

    def __init__(self) -> None:
        super().__init__()
        self.secrets = tuple(value for name in (
            "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "CLICKUP_API_TOKEN", "LLM_API_KEY"
        ) if (value := os.getenv(name, "")))

    def _redact(self, value: str) -> str:
        """Remove token-like strings and exact configured credentials."""
        value = _PATTERNS.sub("[REDACTED]", value)
        for secret in self.secrets:
            value = value.replace(secret, "[REDACTED]")
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        """Sanitize the rendered record and omit exception values/bodies."""
        try:
            rendered = record.getMessage()
        except Exception:
            rendered = str(record.msg)
        record.msg = self._redact(rendered)
        record.args = ()
        if record.exc_info:
            exc_type = record.exc_info[0]
            frames = "".join(traceback.format_tb(record.exc_info[2]))
            # Exception values may contain response bodies, headers, or user text.
            record.exc_text = self._redact(frames + (f"{exc_type.__name__}: [details omitted]" if exc_type else ""))
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = self._redact(record.exc_text)
        return True


def install_log_redaction() -> None:
    """Attach credential and exception sanitization to root handlers."""
    root = logging.getLogger()
    redactor = SecretRedactionFilter()
    for handler in root.handlers:
        handler.addFilter(redactor)
