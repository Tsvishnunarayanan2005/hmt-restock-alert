import os
import sys
import requests

token = os.environ.get("TELEGRAM_BOT_TOKEN")
if not token:
    sys.exit("Set TELEGRAM_BOT_TOKEN in this terminal first.")

response = requests.get(
    f"https://api.telegram.org/bot{token}/getUpdates",
    timeout=20,
)
response.raise_for_status()
payload = response.json()
if not payload.get("ok"):
    sys.exit(f"Telegram API error: {payload}")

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
