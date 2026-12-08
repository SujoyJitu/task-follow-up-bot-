"""Run the Slack bot in Socket Mode."""

import logging
from threading import Event

from slack_bolt.adapter.socket_mode import SocketModeHandler

from adapters.slack_adapter import create_app
from config import SLACK_APP_TOKEN


def main() -> None:
    """Start the Slack connection and stop cleanly on Ctrl+C."""
    logging.basicConfig(level=logging.INFO)
    try:
        app = create_app()
        handler = SocketModeHandler(app, SLACK_APP_TOKEN)
        handler.connect()
        print("Bot is running")
        Event().wait()
    except KeyboardInterrupt:
        print("Bot stopped")
    finally:
        if "handler" in locals():
            handler.close()


if __name__ == "__main__":
    main()
