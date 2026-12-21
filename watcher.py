from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    sangam: { alt: /hmt\s+sangam\s+mgss\s+05(?![a-z0-9])/i, title: /hmt\s+sangam\s+mgss\s+05(?![a-z0-9])/gi },
    inox_yellow: { alt: /hmt\s+inox\s+gold\s+igss\s+05\s+yellow/i, title: /hmt\s+inox\s+gold\s+igss\s+05\s+yellow/gi },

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
        return bool(re.search(r"hmt\s+sangam\s+mgss\s+05(?![a-z0-9])", name, re.I))
    if scope == "inox_yellow":
        return bool(re.search(r"hmt\s+inox\s+gold\s+igss\s+05\s+yellow", name, re.I))
    return False

HMT_STORE_TAREEQ_PRODUCTS = {
    "HMT Tareeq Quartz Sunray Blue": "https://www.hmtwatches.store/product/6a41455b-5f12-4ee9-bec2-185c45f1d569",
    "HMT Tareeq Quartz Turquoise Blue": "https://www.hmtwatches.store/product/7281c42e-604a-4bd9-b011-066aa202eddd",
}

HMT_IN_CATALOG = "https://www.hmtwatches.in/watches"
HMT_IN_NEW_LISTED = HMT_IN_CATALOG + "#menu2"
HMT_IN_PREFIX = "[hmtwatches.in] "
HMT_IN_KNOWN_PRODUCTS = {
    "HMT Kohinoor Quartz B1 Black": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6ImhIWmFEUy9Ea2VDRDgxTmdrQU5md2c9PSIsInZhbHVlIjoiWVl4OTlwWXRTY0JZMldNNituQzljZz09IiwibWFjIjoiMzQ4MjE5ZDEzNTc2ODU3YjZkYzc5MGI2ZTg1YTQ4ZDkyNzQ5YzZjODdkYmJjNWNjNWI3YjVmNGY5YzBlMzMxNCIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Silver": "https://www.hmtwatches.in/product-1148-hmt-kohinoor-quartz-b1-silver",
    "HMT Kohinoor Quartz B1 Dark Blue Matte": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6Iko3QnYvT081Vi9NWCttbFB3b215dHc9PSIsInZhbHVlIjoiN1drVGNnN0VMZEI3KzFRM01VaVFPdz09IiwibWFjIjoiODY0OGU4YzVjYWY1YTAwY2QzOWFjNzliZGVlMWQ3MzZiMDBjYmU3YmVjMzBmMDM5MDZhOWQwMTJjZGM5MzM3NyIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Green (HQ)": "https://hmtwatches.in/product_overview?id=eyJpdiI6IlNZR3JQYXErM3V3OEJvWDZMd2tZb1E9PSIsInZhbHVlIjoiMnorR1prYnFzNnljTW9nTDh6RVBVdz09IiwibWFjIjoiYzVjZmY5NWQ5YjdhMmQ0MDRkZTNiMjk4Y2EwMmVjYjQyNDUwZWExOTBlODIyMmMzNzNmZDAyZGQyYWExYzlkZiIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Grey": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6IkZDMlF3WmYzMTFmTmxtdUUyMjRuZ0E9PSIsInZhbHVlIjoidUZ2cGdkVVlpOCtES3hscHVENkp6UT09IiwibWFjIjoiNjNmY2JhMGFjMmNiMmY3ZjIxMzY5Y2I5ZmY5MTY1ODZjZGU2N2I2OGI3NDVhOGUwYmQ2NjA4NjkxNjFjZDg0NSIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Yellow": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6Im5nRUsrSjJzQVRFNjJ2Z3B0YUhkUmc9PSIsInZhbHVlIjoiREdEWW44c1IwdmFYNVV1NlZncmRGQT09IiwibWFjIjoiNDk5ZTc1NDNjMzBjN2M5MGIyMGNiZjI4MzVkNWQzODk0ZGY4YWMxZTg1M2FkNDA4ZjhjNWRmN2M3OWNkYjA1OCIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Maroon": "https://www.hmtwatches.in/product-1098-hmt-kohinoor-quartz-b1-maroon",
    "HMT Kohinoor Quartz B1 Dark Blue Sunray": "https://hmtwatches.in/product_overview?id=eyJpdiI6InE2b3QweXJmS1o2NVZ0MWRXSjVjQmc9PSIsInZhbHVlIjoiR3cxWmVaU3ZUeXpobVg3NHZUWHJXQT09IiwibWFjIjoiOTIyNmE4NTEzZmY4NjdjMjQ1NDJlZDU4NDI5ODI0NWViNTNmMjQ3YzZlODY3ZmU5NzNmMzZhZGYzMGY3ZjdjYiIsInRhZyI6IiJ9",
    "HMT Kohinoor Quartz B1 Light Blue Sunray": "https://www.hmtwatches.in/product-1108-hmt-kohinoor-quartz-b1-light-blue-sunray",
    "HMT Kohinoor Quartz B1 Pink Sunray": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6IkNtd3l5QWd2TU5ydFlOZWRSdHo4MGc9PSIsInZhbHVlIjoiQTFLaEt2QlZ4OXhtclJRendPZ3k1dz09IiwibWFjIjoiNjQxOTk4MmUyZDZkMDlhOTJiNTk5ZDZiMDY5MWFlZTdmODkzODZjZGNmOWIxY2E4NWQyMjhkMDkxYWNhMDdjMCIsInRhZyI6IiJ9",
    "HMT Sangam MGSS 05 Blue": "https://www.hmtwatches.in/product-243-hmt-sangam-mgss-05-blue",
    "HMT Sangam MGSS 05 Yellow": "https://www.hmtwatches.in/product-1044-hmt-sangam-mgss-05-yellow",
    "HMT Sangam MGSS 05 Grey": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6InFVVWdRWHNsSU5IVDRya1ltclA2MEE9PSIsInZhbHVlIjoiQ01qZjdaTEhTK0E1M1QzVzRyVjA1Zz09IiwibWFjIjoiN2Y1Y2VjYWRmZmY2ZDM4Njc2NjdhYzRlN2IxYjAyOWY1MjYzOTMyZTQ5MThlZmZhNTZlYjQ5ODlmY2I0NzViNiIsInRhZyI6IiJ9",
    "HMT Sangam MGSS 05 Maroon": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6Ijhtc2d0alJRbDM0QW9PMCtkM3ZyZlE9PSIsInZhbHVlIjoiK2E5RDNvS0pTQytyMWphcFlucjROQT09IiwibWFjIjoiYWU4NTMxYTU0MmY1NTkyZGE1YzZhMTUyYTkyOWJiNzY0OTFmN2FhMGM0NzVmNWNmZTJlMmMxNDc5MDU5Y2NjYyIsInRhZyI6IiJ9",
    "HMT Sangam MGSS 05 White": "https://www.hmtwatches.in/product_overview?id=eyJpdiI6IllidFYvdmR4bEVzRFUxTTRZcE9sNnc9PSIsInZhbHVlIjoiNTNpUStvZlh1eERva1pHMU5Qbkdqdz09IiwibWFjIjoiMzk2ZTBkZWY5MzNmZTIxMjQ3ZjJjOTJhMDJkZTBiZWNkMjkzYmY0Nzg5OWIwYmE5ZGI3M2M1YTg2YWEzYTQzMCIsInRhZyI6IiJ9",
    "HMT Tareeq Quartz Sunray Blue": "https://www.hmtwatches.in/product-687-hmt-tareeq-quartz-sunray-blue",
    "HMT Tareeq Quartz Turquoise Blue": "https://www.hmtwatches.in/product-686-hmt-tareeq-quartz-turquoise-blue",
}

HMT_IN_LINK_SELECTOR = 'a[href*="/product-"], a[href*="/product_overview"]'
HMT_IN_CARDS = r"""
links => {
  const norm = value => (value || "").replace(/\s+/g, " ").trim();
  const targetTitle = /HMT\s+(?:Kohinoor\s+Quartz(?:\s+B1)?(?:\s+[A-Za-z]+){0,6}|Sangam\s+MGSS\s+05(?![A-Z0-9])(?:\s+[A-Za-z]+){0,3}|Inox\s+Gold\s+IGSS\s+05\s+Yellow|Tareeq\s+Quartz(?:\s+[A-Za-z]+){0,3})/i;
  const seen = new Set();
  const items = [];
  for (const link of links) {
    const href = link.href;
    if (!href || seen.has(href)) continue;
    seen.add(href);
    let card = link;
    let text = "";
    for (let depth = 0; card && depth < 8; depth++, card = card.parentElement) {
      const candidate = norm(card.innerText);
      if (candidate.length > 0 && candidate.length < 700 && /(?:₹|Rs\.?)/i.test(candidate)) {
        text = candidate;
        break;
      }
    }
    const imageName = norm(card?.querySelector("img[alt]")?.alt);
    const labels = [
      imageName,
      norm(link.getAttribute("aria-label")),
      norm(link.title),
      norm(link.innerText),
      norm(text.match(targetTitle)?.[0])
    ].filter(Boolean);
    const slug = new URL(href).pathname.split("/").pop().replace(/^product-\d+-/, "");
    const slugIsSangam05A = /(?:^|-)sangam-mgss-05a(?:-|$)/i.test(slug);
    const slugWords = slug.replace(/-/g, " ").replace(/\b\w+/g, word => {
      const lower = word.toLowerCase();
      if (["hmt", "mgss", "igss", "b1"].includes(lower)) return lower.toUpperCase();
      return word.charAt(0).toUpperCase() + word.slice(1);
    });
    const slugIsTarget = /hmt kohinoor quartz|hmt sangam mgss 05(?:\s|$)|hmt inox gold igss 05 yellow|hmt tareeq quartz/i.test(slugWords);
    if (slugIsSangam05A) {
      items.push({ href, name: "", text });
      continue;
    }
    const name = slugIsTarget
      ? slugWords
      : (labels.find(value => targetTitle.test(value)) || labels[0] || "");
    items.push({ href, name, text });
  }
  return items;
}
"""

def is_hmt_in_target(name: str) -> bool:
    if re.search(r"automatic|sangam\s+mgss\s+05a(?:\s|$)", name, re.I):
        return False
    return bool(
        re.search(r"hmt\s+kohinoor\s+quartz", name, re.I)
        or re.search(r"hmt\s+sangam\s+mgss\s+05(?:\s|$)", name, re.I)
        or re.search(r"hmt\s+inox\s+gold\s+igss\s+05\s+yellow", name, re.I)
        or re.search(r"hmt\s+tareeq\s+quartz", name, re.I)
    )


def extract_hmt_in_stock_count(page) -> int | None:
    script_blocks = page.locator("script:not([src])").all_text_contents()
    quantities = set()
    for script in script_blocks:
        if "prodInStock" not in script:
            continue
        quantities.update(
            int(value)
            for value in re.findall(
                r"\bvar\s+prodQty\s*=\s*(?:parseInt\(\s*)?[\"']?(\d+)",
                script,
                re.I,
            )
        )
    if len(quantities) == 1:
        return quantities.pop()
    return None


def extract_hmt_store_stock_count(page, expected_sku: str) -> int | None:
    payload_node = page.locator("#__NEXT_DATA__")
    if not payload_node.count():
        return None
    payload_text = payload_node.text_content()
    if not payload_text:
        return None
    try:
        decoded = json.loads(payload_text)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(decoded, dict):
        return None
    props = decoded.get("props", {})
    if not isinstance(props, dict):
        return None
    page_props = props.get("pageProps", {})
    if not isinstance(page_props, dict) or page_props.get("sku") != expected_sku:
        return None
    catalog = page_props.get("catalog", {})
    if not isinstance(catalog, dict):
        return None
    variants = catalog.get("variantsDetails", [])
    if not isinstance(variants, list):
        return None
    variant = next(
        (item for item in variants if isinstance(item, dict) and item.get("sku") == expected_sku),
        None,
    )
    if not variant:
        return None
    attributes = variant.get("variantAttributes", {})
    if not isinstance(attributes, dict):
        return None
    buying_options = attributes.get("buyingOptions", {})
    if not isinstance(buying_options, dict):
        return None
    single_purchase = buying_options.get("singlePurchase", {})
    if not isinstance(single_purchase, dict):
        return None
    availability = single_purchase.get("availability", {})
    if not isinstance(availability, dict):
        return None
    value = availability.get("currentStock")
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d+", value):
        return int(value)
    return None


def belongs_to_family(name: str, family: str) -> bool:
    name = name.removeprefix(HMT_IN_PREFIX)
    if re.search(r"automatic", name, re.I):
        return False
    patterns = {
        "kohinoor": r"hmt\s+kohinoor\s+quartz",
        "sangam": r"hmt\s+sangam\s+mgss\s+05(?:\s|$)",
        "tareeq": r"hmt\s+tareeq\s+quartz",
        "inox_yellow": r"hmt\s+inox\s+gold\s+igss\s+05\s+yellow",
    }
    return bool(re.search(patterns[family], name, re.I))


def collect_hmt_in_stock(page, family: str) -> tuple[dict[str, bool], dict[str, int]]:
    candidates: dict[str, str] = {}
    catalog_views = (
        ("catalog", HMT_IN_CATALOG),
        ("NEWLY LISTED", HMT_IN_NEW_LISTED),
    )
    for view_name, view_url in catalog_views:
        page.goto(view_url, wait_until="domcontentloaded", timeout=60000)
        page.locator("body").wait_for(state="visible", timeout=30000)
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except PlaywrightTimeoutError:
            pass
        try:
            page.locator(HMT_IN_LINK_SELECTOR).first.wait_for(state="attached", timeout=30000)
        except PlaywrightTimeoutError:
            title = page.title()
            excerpt = page.locator("body").inner_text(timeout=5000)[:500]
            raise RuntimeError(
                f"HMT .in {view_name} view rendered no product links. Page title: {title!r}; visible text: {excerpt!r}"
            ) from None

        view_candidates: dict[str, str] = {}
        previous_count = -1
        for _ in range(60):
            links = page.locator(HMT_IN_LINK_SELECTOR)
            items = links.evaluate_all(HMT_IN_CARDS)
            raw_link_count = links.count()
            if not items and raw_link_count:
                raise RuntimeError(
                    f"HMT .in {view_name} view had {raw_link_count} product links, but the scanner extracted none."
                )
            for item in items:
                name = item.get("name", "").strip()
                if is_hmt_in_target(name) and belongs_to_family(name, family):
                    view_candidates[item["href"]] = name
            if len(items) == previous_count:
                break
            previous_count = len(items)
            load_more = page.locator("#loadMoreBtnData")
            if not load_more.count() or not load_more.is_visible():
                break
            try:
                load_more.click(timeout=10000)
                page.wait_for_function(
                    """({selector, previous}) => new Set(Array.from(document.querySelectorAll(selector)).map(a => a.href)).size > previous""",
                    arg={"selector": HMT_IN_LINK_SELECTOR, "previous": len(items)},
                    timeout=10000,
                )
            except PlaywrightTimeoutError:
                break

        if not previous_count:
            raise RuntimeError(f"HMT .in {view_name} scan completed without any product links.")
        candidates.update(view_candidates)
        print(
            f"HMT .in {view_name}: scanned {previous_count} unique product links; "
            f"found {len(view_candidates)} matching models."
        )
    for name, url in HMT_IN_KNOWN_PRODUCTS.items():
        if belongs_to_family(name, family):
            candidates.setdefault(url, name)
    print(f"HMT .in catalog and NEWLY LISTED: checking {len(candidates)} matching and confirmed product pages.")
    for url, name in candidates.items():
        print(f"HMT .in target candidate: {name!r} ({url})")
    found: dict[str, bool] = {}
    stock_counts: dict[str, int] = {}
    for url, fallback_name in candidates.items():
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.locator("body").wait_for(state="visible", timeout=30000)
        final_url = page.url
        # HMT currently redirects some older indexed product URLs to its homepage.
        # Never treat the homepage or its banners as a product stock result.
        if not re.search(r"/product(?:_overview|-)", final_url, re.I):
            print(f"HMT .in product page unavailable (redirected); status skipped for {fallback_name!r}: {final_url}")
            continue
        body = page.locator("body").inner_text(timeout=10000)
        title = ""
        try:
            title = page.locator("h1").first.inner_text(timeout=3000).strip()
        except PlaywrightTimeoutError:
            title = fallback_name
        if not is_hmt_in_target(title) or (is_hmt_in_target(fallback_name) and len(fallback_name) > len(title)):
            title = fallback_name
        lower = body.lower()
        if re.search(r"out\s+of\s+stock|sold\s*out|coming\s+soon|notify\s+me", lower):
            available = False
        elif re.search(r"add\s+to\s+cart|buy\s+now|in\s+stock", lower):
            available = True
        else:
            print(f"HMT .in stock status unavailable; status skipped for {title!r}.")
            continue
        key = HMT_IN_PREFIX + title
        found[key] = available
        count = extract_hmt_in_stock_count(page)
        if available and count is not None and count > 0:
            stock_counts[key] = count
            print(f"HMT .in reported quantity: {title!r} = {count}")
        print(f"HMT .in stock result: {title!r} = {'in stock' if available else 'out of stock'}")
    if not found and candidates:
        raise RuntimeError(
            "HMT .in catalog loaded product links, but none matched the configured Kohinoor Quartz, "
            "Sangam MGSS 05, Inox Gold IGSS 05 Yellow, or Tareeq Quartz models. Keeping previous state."
        )
    print(f"Recognized {len(found)} watched products on hmtwatches.in.")
    return found, stock_counts

def collect_watch_stock(family: str) -> tuple[dict[str, bool], dict[str, int]]:
    result: dict[str, bool] = {}
    stock_counts: dict[str, int] = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(user_agent=USER_AGENT)
            for scope, page_url in WATCHES.items():
                if scope != family:
                    continue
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
            for fallback_name, url in HMT_STORE_TAREEQ_PRODUCTS.items():
                if family != "tareeq":
                    continue
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.locator("body").wait_for(state="visible", timeout=30000)
                body = page.locator("body").inner_text(timeout=10000)
                try:
                    title = page.locator("h1").first.inner_text(timeout=3000).strip()
                except PlaywrightTimeoutError:
                    title = fallback_name
                if (
                    not re.search(r"hmt\s+tareeq\s+quartz", title, re.I)
                    or not re.search(r"sunray\s+blue|turquoise\s+blue", title, re.I)
                ):
                    title = fallback_name
                lower = body.lower()
                visible_status = None
                if re.search(r"out\s+of\s+stock|sold\s*out|coming\s+soon|notify\s+me", lower):
                    visible_status = False
                elif re.search(r"add\s+to\s+cart|buy\s+now|in\s+stock", lower):
                    visible_status = True
                store_count = extract_hmt_store_stock_count(page, url.rsplit("/", 1)[-1])
                if store_count is not None:
                    available = store_count > 0
                    if visible_status is not None and visible_status != available:
                        raise RuntimeError(f"HMT .store stock quantity conflicts with the product page status for {title!r}; keeping previous state.")
                    if available:
                        stock_counts[title] = store_count
                        print(f"HMT .store reported quantity: {title!r} = {store_count}")
                elif visible_status is not None:
                    available = visible_status
                else:
                    raise RuntimeError(f"Could not determine stock status for HMT .store product {title!r}; keeping previous state.")
                result[title] = available
                print(f"HMT .store direct product result: {title!r} = {'in stock' if available else 'out of stock'}")
                page.close()
            in_page = context.new_page()
            in_results, in_counts = collect_hmt_in_stock(in_page, family)
            result.update(in_results)
            stock_counts.update(in_counts)
        finally:
            browser.close()
    return result, stock_counts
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
    if STATE_FILE.exists():
        previous_data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        previous_available = set(previous_data.get("available", []))
        initialized = bool(previous_data.get("initialized"))
        in_site_initialized = bool(previous_data.get("hmtwatches_in_model_count", 0))
    else:
        previous_data = {}
        previous_available = set()
        initialized = False
        in_site_initialized = False

    current_available = set(previous_available)
    in_site_model_count = previous_data.get("hmtwatches_in_model_count", 0)
    errors = []
    families = ("kohinoor", "sangam", "tareeq", "inox_yellow")
    with ThreadPoolExecutor(max_workers=len(families)) as executor:
        futures = {executor.submit(collect_watch_stock, family): family for family in families}
        for future in as_completed(futures):
            family = futures[future]
            try:
                current, stock_counts = future.result()
                if not current:
                    raise RuntimeError("No stock results for this watch family.")
                available = {name for name, status in current.items() if status}
                newly_available = sorted(available - previous_available) if initialized else []
                if not in_site_initialized:
                    newly_available = [name for name in newly_available if not name.startswith(HMT_IN_PREFIX)]
                if newly_available:
                    lines = "\n".join(
                        f"• {name} — Stock: {stock_counts[name]}" if name in stock_counts else f"• {name}"
                        for name in newly_available
                    )
                    send_telegram(
                        "HMT watch restock alert\n\n" + lines
                        + "\n\nCheck availability:\n"
                        + "\n".join([*WATCHES.values(), *HMT_STORE_TAREEQ_PRODUCTS.values(), HMT_IN_CATALOG, HMT_IN_KNOWN_PRODUCTS["HMT Tareeq Quartz Sunray Blue"], HMT_IN_KNOWN_PRODUCTS["HMT Tareeq Quartz Turquoise Blue"]])
                    )
                # Unknown or skipped products retain their previous state.
                current_available.difference_update(current)
                current_available.update(available)
                if any(name.startswith(HMT_IN_PREFIX) for name in current):
                    in_site_model_count = max(1, in_site_model_count)
                print(f"{family}: checked {len(current)} products; {len(available)} available.")
            except Exception as exc:
                errors.append(family)
                print(f"{family} watcher failed: {exc}")

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "initialized": initialized or not errors,
        "hmtwatches_in_initialized": in_site_model_count > 0,
        "hmtwatches_in_model_count": in_site_model_count,
        "available": sorted(current_available),
    }
    new_text = json.dumps(state, indent=2, ensure_ascii=False) + "\n"
    old_text = STATE_FILE.read_text(encoding="utf-8") if STATE_FILE.exists() else ""
    if old_text != new_text:
        STATE_FILE.write_text(new_text, encoding="utf-8")
        print("Availability state updated.")
    else:
        print("No availability changes.")
    print(f"Recorded {len(current_available)} available watched models.")
    if errors:
        raise RuntimeError("Watchers failed: " + ", ".join(errors))

if __name__ == "__main__":
    main()

