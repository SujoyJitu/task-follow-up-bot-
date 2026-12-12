"""Exercise update parsing against the configured LLM."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from brain.updates import parse_reply

SAMPLES = [
    "70% hoye geche, kal 5tay submit korbo",
    "I will submit it by 5am",
    "ar ektu baki, ajke raat 10 tar moddhe dibo",
    "ok dekhchi",
    "shesh hoye geche, review er jonno ready",
    "ekhono shuru kori nai, kalke korbo",
]


def main() -> None:
    """Parse samples with a quota-friendly pause."""
    for index, sample in enumerate(SAMPLES):
        parsed, used_llm = parse_reply(sample)
        print(f"{sample!r}: llm={used_llm} {parsed}")
        if index + 1 < len(SAMPLES):
            time.sleep(5)


if __name__ == "__main__":
    main()
