# Deployment

Run only ONE instance of the bot at a time. The process lock also prevents a second local instance from starting.

## Windows

1. Install Python and clone the repository.
2. Create `.venv`, install dependencies with `pip install -r requirements.txt`, and configure `.env`.
3. Start `run_windows.bat`. It restarts the bot after an error.
4. Prevent sleep while the bot is running: open **Settings > System > Power & battery > Screen and sleep** and set sleep to **Never** while plugged in.

## Ubuntu server

1. Install Python 3, venv support, and Git: `sudo apt update && sudo apt install python3 python3-venv git`.
2. Clone the private repository into `/opt/task-followup-bot` and set its ownership for the service user.
3. Create and populate the virtual environment:

   ```sh
   cd /opt/task-followup-bot
   python3 -m venv venv
   venv/bin/pip install -r requirements.txt
   cp .env.example .env
   nano .env
   ```

4. Edit `deploy/task-followup-bot.service` if the service user or path differs, then install and start it:

   ```sh
   sudo cp deploy/task-followup-bot.service /etc/systemd/system/task-followup-bot.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now task-followup-bot
   ```

5. View service and application logs:

   ```sh
   sudo journalctl -u task-followup-bot -f
   tail -f /opt/task-followup-bot/logs/bot.log
   ```

6. Update the code and restart:

   ```sh
   cd /opt/task-followup-bot
   git pull
   venv/bin/pip install -r requirements.txt
   sudo systemctl restart task-followup-bot
   ```

## Restore a database backup

Stop the service, copy a chosen `data/backups/followups-YYYYMMDD-HHMM.db` over `data/followups.db`, then start the service again:

```sh
sudo systemctl stop task-followup-bot
cp data/backups/followups-YYYYMMDD-HHMM.db data/followups.db
sudo systemctl start task-followup-bot
```
