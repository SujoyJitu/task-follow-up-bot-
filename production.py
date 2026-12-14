"""Small production helpers for process locking and alert throttling."""

import os
import time
from pathlib import Path
from threading import Lock
from typing import Callable


def parse_list_ids(value: str, fallback: str = "") -> tuple[str, ...]:
    """Parse comma separated list IDs, using the legacy ID as fallback."""
    parsed = tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    return parsed or ((fallback.strip(),) if fallback.strip() else ())


def process_is_running(pid: int) -> bool:
    """Return whether a process identifier is known to be alive."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if handle:
                ctypes.windll.kernel32.CloseHandle(handle)
                return True
            return False
        except (AttributeError, OSError):
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def acquire_lock(path: Path, pid: int | None = None) -> bool:
    """Create a process lock, replacing it only when its owner is stale."""
    path.parent.mkdir(parents=True, exist_ok=True)
    current_pid = pid or os.getpid()
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            old_pid = int(path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            old_pid = -1
        if process_is_running(old_pid):
            return False
        try:
            path.unlink()
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileNotFoundError, FileExistsError, OSError):
            return False
    with os.fdopen(descriptor, "w", encoding="ascii") as lock_file:
        lock_file.write(str(current_pid))
    return True


class AlertRateLimiter:
    """Allow one alert in each configured time interval."""

    def __init__(self, interval_seconds: float = 600.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.interval_seconds = interval_seconds
        self.clock = clock
        self._last_sent: float | None = None
        self._lock = Lock()

    def run(self, send: Callable[[], None]) -> bool:
        """Send at most one alert during the interval; never propagate send errors."""
        with self._lock:
            now = self.clock()
            if self._last_sent is not None and now - self._last_sent < self.interval_seconds:
                return False
            self._last_sent = now
        try:
            send()
            return True
        except Exception:
            return False
