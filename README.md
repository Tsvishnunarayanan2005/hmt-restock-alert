# HMT Kohinoor Restock Alert

Checks the watched non-automatic HMT Kohinoor Quartz models, Sangam MGSS 05 color variants, HMT Inox Gold IGSS 05 Yellow, and Tareeq Quartz Sunray Blue and Turquoise Blue on hmtwatches.store and hmtwatches.in. It sends a Telegram message when a watched model changes from sold out to available.

## Where it runs

A single cron-job.org job dispatches the GitHub Actions checker every 3 minutes, 24/7, in Asia/Kolkata. cron-job.org is free at this interval, and standard GitHub-hosted runners are free for this public repository. Your laptop and phone do not need to stay on; Telegram can deliver the alert to both. The previous separate peak-hour jobs are paused. The repository is public, so the source and saved stock snapshot are public. The Telegram bot token is only read from an Actions secret and must never be committed.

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
5. The cron-job.org schedule dispatches the checker every 3 minutes all day. It continues until you disable that job in cron-job.org.

## Alerts and state

The monitor alerts only on a new in-stock transition for a watched model. When a page exposes a numeric inventory field, restock alerts include that count as a snapshot from the check; it can change before you order. The checker reads the count from hmtwatches.in detail pages and from the two directly monitored Tareeq pages on hmtwatches.store. Other .store search results may still produce availability alerts without a quantity. It skips the first run to establish a baseline and avoids repeat alerts while a model remains in stock. The current availability snapshot is saved in `data/state.json`.

On hmtwatches.in, the checker scans the watches catalog and loads additional products with **Load More**. That catalog includes the **NEWLY LISTED** section, so matching Kohinoor Quartz, Sangam MGSS 05, Inox Gold IGSS 05 Yellow, and Tareeq Quartz listings are included. It ignores unrelated new models. “Coming Soon” is treated as unavailable; a listing alone does not trigger an in-stock alert. If HMT changes its page layout, a watched product is not listed there, or automated access fails, that site may not yield a status; review the run log under **Actions**. The hmtwatches.store search checks are retained.

The GitHub Action runs the checker in the cloud; it does not switch execution between your laptop and phone. Both devices can receive the Telegram alert.

## Local manual run

With Python installed, set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in your terminal, then run `python watcher.py`. The recurring 3-minute schedule is managed by cron-job.org.
