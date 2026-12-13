# HMT Kohinoor Restock Alert

Checks the watched non-automatic HMT Kohinoor Quartz models, Sangam MGSS 05 color variants, and HMT Inox Gold IGSS 05 Yellow on both hmtwatches.store and hmtwatches.in. It sends a Telegram message when a watched model changes from sold out to available.

## Where it runs

The scheduled check runs on GitHub Actions in the cloud. Your laptop and phone do not need to stay on; Telegram can deliver the alert to both. It checks at 10:00 AM and 11:30 AM IST daily through January 12, 2027 (30 days from setup). The repository is public, so the source and saved stock snapshot are public. The Telegram bot token is only read from an Actions secret and must never be committed.

## One-time setup

1. In Telegram, open your bot and send `/start`.
2. Get your chat ID on your Windows PC:
   - Install the small helper dependency: `python -m pip install requests`
   - Run `python get_chat_id.py`. It asks for your bot token with hidden input; the token is not saved or printed.
   - Copy the numeric chat ID it prints.
3. In this repository, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN`: the token from BotFather
   - `TELEGRAM_CHAT_ID`: the numeric chat ID from step 2
4. Go to **Actions → HMT Kohinoor Restock Alert → Run workflow** once. This records the current stock as the baseline; it does not send an alert for watches that are already available.
5. The workflow checks both official HMT sites at 10:00 AM and 11:30 AM IST daily through January 12, 2027. GitHub may start scheduled runs a little after the requested time.

## Alerts and state

The monitor alerts only on a new in-stock transition for a watched model. It skips the first run to establish a baseline and avoids repeat alerts while a model remains in stock. The current availability snapshot is saved in `data/state.json`.

The checker discovers matching products in the hmtwatches.in catalog and reads their product pages. If HMT changes its page layout, a watched product is not listed there, or automated access fails, that site may not yield a status; review the run log under **Actions**. The existing hmtwatches.store search checks are retained.

The GitHub Action runs the checker in the cloud; it does not switch execution between your laptop and phone. Both devices can receive the Telegram alert.

## Local manual run

With Python installed, set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in your terminal, then run `python watcher.py`. The twice-daily schedule is managed by GitHub Actions.
