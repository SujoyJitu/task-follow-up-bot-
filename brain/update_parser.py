"""Rule-based parsing used when the language model is unavailable."""

import re
from typing import Any


def parse_update_fallback(text: str) -> dict[str, Any]:
    """Extract simple progress and completion signals from a reply."""
    match = re.search(r"(\d{1,3})\s*%", text)
    percent = int(match.group(1)) if match and int(match.group(1)) <= 100 else None
    final = bool(re.search(r"\b(done|submitted|shesh|jomo dilam)\b", text, re.I))
    found = percent is not None or final
    return {"is_update": found or len(text.strip()) >= 8, "progress_percent": percent,
            "progress_note": None, "eta_iso": None, "eta_assumption": None,
            "is_final_submit": final, "blocker": None}
