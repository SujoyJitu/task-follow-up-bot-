"""Send a test Slack DM to the configured user."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.slack_adapter import send_dm
from config import BOSS_SLACK_USER_ID, validate_slack_config


def main() -> None:
    """Send one test message and report the result."""
    try:
        validate_slack_config()
        send_dm(BOSS_SLACK_USER_ID, "Test DM from Task Followup Bot")
        print("DM sent successfully.")
    except Exception as error:
        print(f"DM send failed: {error}")


if __name__ == "__main__":
    main()
