import os
import sys
import requests

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if not token:
    sys.exit("Set TELEGRAM_BOT_TOKEN in this terminal first.")

try:
    response = requests.get(
        f"https://api.telegram.org/bot{token}/getUpdates",
        timeout=20,
    )
except requests.RequestException:
    sys.exit("Telegram request failed; details are hidden to protect the bot token.")

if response.status_code != 200:
    sys.exit(f"Telegram API returned HTTP {response.status_code}; response hidden.")
try:
    payload = response.json()
except ValueError:
    sys.exit("Telegram returned an unreadable response; details hidden.")
if not payload.get("ok"):
    sys.exit("Telegram could not provide updates. Check the bot token and try again.")

chats = {}
for update in payload.get("result", []):
    message = update.get("message") or update.get("edited_message")
    if not message:
        continue
    chat = message.get("chat", {})
    if chat.get("type") == "private" and chat.get("id") is not None:
        chats[str(chat["id"])] = chat.get("first_name", "private chat")

if not chats:
    sys.exit("No private chat found. Open your bot, send /start, and run this again.")

for chat_id, label in chats.items():
    print(f"{label}: {chat_id}")
