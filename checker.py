import os
import json
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# For testing, the Kannadiga (in stock) is active.
# To go back to the real watch, comment the Kannadiga line and uncomment the Gandaberunda line.
PRODUCT_URL = (
    "https://hmtwatches.in/"
    # "product-1179-hmt-womens-gandaberunda-jlss-01"
    "product-1254-hmt-kannadiga-ladies-jlgg-01"
)

STATE_FILE = Path("state.json")
TOPIC = os.environ["NTFY_TOPIC"]


def check_stock():
    response = requests.get(
        PRODUCT_URL,
        headers={"User-Agent": "Mozilla/5.0 HMTStockChecker/1.0"},
        timeout=20,
    )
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

        # No onclick check: the site's JS function names may differ per product.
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

    # Debug output so the Action log shows what the page actually looked like
    print("DEBUG stock_text:", repr(stock_text))
    for button in actions:
        print("DEBUG button:", str(button)[:500])

    raise RuntimeError("Stock status unclear; refusing to guess")


def main():
    current = check_stock()

    previous = json.loads(STATE_FILE.read_text())["status"]

    print(f"Previous: {previous}")
    print(f"Current:  {current}")

    if previous == "out_of_stock" and current == "in_stock":
        print("RESTOCK DETECTED!")

        result = requests.post(
            f"https://ntfy.sh/{TOPIC}",
            data=(
                "HMT Women's Gandaberunda JLSS 01 "
                "is BACK IN STOCK! Price: Rs 2,499"
            ),
            headers={
                "Title": "HMT WATCH RESTOCK!",
                "Priority": "urgent",
                "Click": PRODUCT_URL,
                "Tags": "watch",
            },
            timeout=20,
        )
        result.raise_for_status()

        print("Notification sent!")

    STATE_FILE.write_text(
        json.dumps({"status": current}, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
