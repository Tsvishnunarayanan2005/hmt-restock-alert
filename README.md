# HMT Kohinoor Restock Alert

Checks the official HMT Kohinoor search page once an hour and sends a Telegram message when a Quartz model changes from sold out to available. The automatic model is excluded.

## Where it runs

The scheduled check runs on GitHub Actions in the cloud. Your laptop and phone do not need to stay on; Telegram can deliver the alert to both. The repository is public, so the source and saved stock snapshot are public. The Telegram bot token is only read from an Actions secret and must never be committed.

## One-time setup

1. In Telegram, open your bot and send `/start`.
2. Get the chat ID on your Windows PC:
   - Install dependencies: `python -m pip install -r requirements.txt`
   - In PowerShell, set the token for this terminal: `$env:TELEGRAM_BOT_TOKEN="your-token"`
   - Run: `python get_chat_id.py`
   - Copy the numeric chat ID it prints. Do not share or commit the bot token.
3. In this repository, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN`: the token from BotFather
   - `TELEGRAM_CHAT_ID`: the numeric chat ID from step 2
4. Go to **Actions → HMT Kohinoor Restock Alert → Run workflow** once. This records the current stock as the baseline; it does not send an alert for watches that are already available.
5. The workflow then checks hourly, near minute 17 of each hour.

## Alerts and state

The monitor alerts only on a new in-stock transition for a Quartz model. It skips the first run to establish a baseline and avoids repeat alerts while a model remains in stock. The current availability snapshot is saved in `data/state.json`.

If HMT changes its page layout or blocks automated access, the workflow will fail safely and will not send a false restock alert. Review the run log under **Actions**.

## Local manual run

With Python installed, set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in your terminal, then run `python watcher.py`. The hourly schedule is managed by GitHub Actions.
