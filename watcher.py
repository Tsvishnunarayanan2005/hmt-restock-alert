from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

WATCHES = {
    "kohinoor": "https://www.hmtwatches.store/search/kohinoor",
    "sangam": "https://www.hmtwatches.store/search/sangam",
    "inox_yellow": "https://www.hmtwatches.store/search/igss%2005%20yellow",
}
STATE_FILE = Path(os.environ.get("STATE_FILE", "data/state.json"))
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
USER_AGENT = os.environ.get(
    "HMT_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
)

CARD_SCAN = r"""
(scope) => {
  const stockWords = /sold\s*out|soldout|out\s*of\s*stock|add\s*to\s*cart|buy\s*now|in\s*stock|available|choose\s*options/i;
  const patterns = {
    kohinoor: { alt: /hmt\s+kohinoor/i, title: /hmt\s+kohinoor/gi },
    sangam: { alt: /hmt\s+sangam\s+mgss\s+05/i, title: /hmt\s+sangam\s+mgss\s+05/gi },
    inox_yellow: { alt: /hmt\s+inox\s+gold\s+igss\s+05\s+yellow/i, title: /hmt\s+inox\s+gold\s+igss\s+05\s+yellow/gi }
  };
  const pattern = patterns[scope];
  if (!pattern) return [];
  const images = Array.from(document.querySelectorAll("img[alt]")).filter(img => pattern.alt.test(img.alt || ""));
  const products = new Map();
  for (const image of images) {
    const name = (image.alt || "").replace(/\s+/g, " ").trim();
    if (/automatic/i.test(name)) continue;
    let node = image.parentElement;
    let cardText = "";
    for (let depth = 0; node && depth < 9; depth++, node = node.parentElement) {
      const text = (node.innerText || "").replace(/\s+/g, " ").trim();
      const productCount = (text.match(pattern.title) || []).length;
      if (text.length < 700 && productCount === 1 && /₹\s*[\d,]+/.test(text) && stockWords.test(text)) { cardText = text; break; }
    }
    if (!cardText) {
      let fallback = image.parentElement;
      for (let depth = 0; fallback && depth < 7; depth++, fallback = fallback.parentElement) {
        const text = (fallback.innerText || "").replace(/\s+/g, " ").trim();
        const productCount = (text.match(pattern.title) || []).length;
        if (text.length < 500 && productCount === 1 && /₹\s*[\d,]+/.test(text)) { cardText = text; break; }
      }
    }
    const lower = cardText.toLowerCase();
    let status = "unknown";
    if (/sold\s*out|soldout|out\s*of\s*stock|unavailable/.test(lower)) status = "out";
    else if (/add\s*to\s*cart|buy\s*now|in\s*stock|available|choose\s*options/.test(lower)) status = "in";
    const key = name.toLowerCase();
    const prior = products.get(key);
    if (!prior || prior.status === "unknown") products.set(key, { name, status });
  }
  return Array.from(products.values());
}
"""
def is_watched_product(name: str, scope: str) -> bool:
    if re.search(r"automatic", name, re.I):
        return False
    if scope == "kohinoor":
        return bool(re.search(r"hmt\s+kohinoor", name, re.I) and re.search(r"quartz", name, re.I))
    if scope == "sangam":
        return bool(re.search(r"hmt\s+sangam\s+mgss\s+05", name, re.I))
    if scope == "inox_yellow":
        return bool(re.search(r"hmt\s+inox\s+gold\s+igss\s+05\s+yellow", name, re.I))
    return False


def collect_watch_stock() -> dict[str, bool]:
    result: dict[str, bool] = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(user_agent=USER_AGENT)
            for scope, page_url in WATCHES.items():
                page = context.new_page()
                page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                page.locator("body").wait_for(state="visible", timeout=30000)
                remove_filter = page.get_by_role("button", name=re.compile(r"Remove\s+In\s+Stock", re.I))
                if remove_filter.count():
                    remove_filter.first.click(timeout=15000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=20000)
                    except PlaywrightTimeoutError:
                        pass
                try:
                    page.get_by_text(re.compile(r"Results?\s+found", re.I)).first.wait_for(timeout=5000)
                except PlaywrightTimeoutError:
                    title_pattern = {
                        "kohinoor": r"HMT\s+Kohinoor\s+Quartz",
                        "sangam": r"HMT\s+Sangam",
                        "inox_yellow": r"HMT\s+Inox\s+Gold\s+IGSS\s+05\s+Yellow",
                    }[scope]
                    try:
                        page.get_by_text(re.compile(title_pattern, re.I)).first.wait_for(timeout=25000)
                    except PlaywrightTimeoutError:
                        title, excerpt = page.title(), page.locator("body").inner_text(timeout=5000)[:500]
                        raise RuntimeError(f"HMT {scope} search page did not render target products. Page title: {title!r}; visible text: {excerpt!r}") from None
                products = page.evaluate(CARD_SCAN, scope)
                if not products:
                    raise RuntimeError(f"No watched products were recognized on HMT {scope}; keeping previous state.")
                unknown, recognized = [], 0
                for product in products:
                    name = product.get("name", "").strip()
                    if not name or not is_watched_product(name, scope):
                        continue
                    recognized += 1
                    status = product.get("status")
                    if status == "in":
                        result[name] = True
                    elif status == "out":
                        result[name] = False
                    else:
                        unknown.append(name)
                if unknown:
                    raise RuntimeError("Could not determine stock status for: " + ", ".join(unknown) + ". Keeping previous state.")
                if not recognized:
                    raise RuntimeError(f"No target models were recognized on HMT {scope}; keeping previous state.")
        finally:
            browser.close()
    return result
def send_telegram(text: str) -> None:
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID as environment variables.")
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": True},
            timeout=30,
        )
    except requests.RequestException:
        raise RuntimeError("Telegram request failed; details are hidden to protect the bot token.") from None
    if response.status_code != 200:
        raise RuntimeError(f"Telegram API returned HTTP {response.status_code}; response hidden.")
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError("Telegram returned an unreadable response; details hidden.") from None
    if not payload.get("ok"):
        raise RuntimeError("Telegram rejected the alert; response details hidden.")

def main() -> None:
    if os.environ.get("TELEGRAM_TEST", "").strip().lower() in {"1", "true", "yes"}:
        send_telegram("✅ HMT restock checker test: Telegram notifications are connected.")
        print("Telegram test message sent.")
    current = collect_watch_stock()
    current_available = sorted(name for name, available in current.items() if available)

    if STATE_FILE.exists():
        previous_data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        previous_available = set(previous_data.get("available", []))
        initialized = bool(previous_data.get("initialized"))
    else:
        previous_available = set()
        initialized = False

    # First run establishes a baseline; it does not alert for an already-available watch.
    if initialized:
        newly_available = sorted(set(current_available) - previous_available)
        if newly_available:
            lines = "\n".join(f"• {name}" for name in newly_available)
            send_telegram(
                "HMT watch restock alert\n\n"
                + lines
                + "\n\nCheck availability:\n" + "\n".join(WATCHES.values())
            )

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = {"initialized": True, "available": current_available}
    new_text = json.dumps(state, indent=2, ensure_ascii=False) + "\n"
    old_text = STATE_FILE.read_text(encoding="utf-8") if STATE_FILE.exists() else ""
    if old_text != new_text:
        STATE_FILE.write_text(new_text, encoding="utf-8")
        print("Availability state updated.")
    else:
        print("No availability changes.")
    print(f"Recognized {len(current)} watched models; {len(current_available)} currently available.")

if __name__ == "__main__":
    main()
