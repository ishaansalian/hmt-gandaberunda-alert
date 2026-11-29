import os
import json
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://hmtwatches.in/"

# Add or remove watches here. The key is a short ID used in state.json.
PRODUCTS = {
    "gandaberunda": {
        "name": "HMT Women's Gandaberunda JLSS 01",
        "url": BASE + "product-1179-hmt-womens-gandaberunda-jlss-01",
    },
    "sangam-turquoise": {
        "name": "HMT Sangam MGSS 06 Turquoise Blue",
        "url": BASE + "product-1206-hmt-sangam-mgss-06-turquoise-blue",
    },
    "sangam-white": {
        "name": "HMT Sangam MGSS 06 White",
        "url": BASE + "product-1205-hmt-sangam-mgss-06-white",
    },
}

STATE_FILE = Path("state.json")
TOPIC = os.environ["NTFY_TOPIC"]
HEADERS = {"User-Agent": "Mozilla/5.0 HMTStockChecker/1.0"}


def check_stock(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    product = soup.select_one("._product-detail-content")

    if product is None:
        raise RuntimeError("Could not find product section")

    stock_text = " ".join(
        item.get_text(" ", strip=True).lower()
        for item in product.select(".vote")
    )

    out_of_stock = "out of stock" in stock_text

    actions = product.select(".action a, .action button")
    if not actions:
        raise RuntimeError("Could not find product purchase controls")

    available = False

    for button in actions:
        label = button.get_text(" ", strip=True).lower()
        classes = " ".join(button.get("class", [])).lower()

        if (
            ("add to cart" in label or "buy now" in label)
            and not button.has_attr("disabled")
            and button.get("aria-disabled") != "true"
            and "disabled" not in classes
        ):
            available = True

    if out_of_stock and available:
        raise RuntimeError("Conflicting stock indicators")

    if out_of_stock:
        return "out_of_stock"

    if available:
        return "in_stock"

    print("DEBUG stock_text:", repr(stock_text))
    for button in actions:
        print("DEBUG button:", str(button)[:500])

    raise RuntimeError("Stock status unclear; refusing to guess")


def notify(name, url):
    result = requests.post(
        f"https://ntfy.sh/{TOPIC}",
        data=f"{name} is BACK IN STOCK!",
        headers={
            "Title": "HMT WATCH RESTOCK!",
            "Priority": "urgent",
            "Click": url,
            "Tags": "watch",
        },
        timeout=20,
    )
    result.raise_for_status()


def load_state():
    if not STATE_FILE.exists():
        return {}
    try:
        data = json.loads(STATE_FILE.read_text())
    except json.JSONDecodeError:
        return {}
    # Ignore the old single-watch format ({"status": ...})
    return {k: v for k, v in data.items() if k in PRODUCTS}


def main():
    state = load_state()
    failures = []

    for key, info in PRODUCTS.items():
        print(f"--- {info['name']} ---")
        try:
            current = check_stock(info["url"])
        except Exception as e:
            print(f"ERROR: {e}")
            failures.append(key)
            continue  # keep the previous state for this watch

        previous = state.get(key)  # None the first time we see a watch
        print(f"Previous: {previous}")
        print(f"Current:  {current}")

        if previous == "out_of_stock" and current == "in_stock":
            print("RESTOCK DETECTED!")
            notify(info["name"], info["url"])
            print("Notification sent!")

        state[key] = current

    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")

    if failures:
        print(f"Failed to check: {', '.join(failures)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
