"""Open the Streamlit Community Cloud app in a headless browser so it does not go to sleep.

Community Cloud puts an app to sleep after a period without visits and only counts a visit
from a real browser, so a plain HTTP request is not enough. If the app is already asleep,
the script presses the wake-up button. It exits with code 1 when the app does not load.

Usage: python scripts/keepalive.py [URL]
"""

from __future__ import annotations

import re
import sys
import time

from playwright.sync_api import Page, sync_playwright

DEFAULT_URL = "https://italy-power-prices.streamlit.app/"
WAKE_BUTTON = re.compile(r"get this app back up", re.IGNORECASE)
LOAD_TIMEOUT_S = 240


def app_loaded(page: Page) -> bool:
    """True when the Streamlit app has rendered, in the page or in its iframe."""
    return any(frame.locator('[data-testid="stApp"]').count() > 0 for frame in page.frames)


def main(url: str) -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)

        woke = False
        deadline = time.monotonic() + LOAD_TIMEOUT_S
        while time.monotonic() < deadline:
            if app_loaded(page):
                print(f"App is up{' (woken from sleep)' if woke else ''}: {url}")
                browser.close()
                return 0
            button = page.get_by_role("button", name=WAKE_BUTTON)
            if not woke and button.count() > 0:
                print("App was asleep: pressing the wake-up button")
                button.first.click()
                woke = True
            page.wait_for_timeout(5_000)

        page.screenshot(path="keepalive-failure.png", full_page=True)
        browser.close()
        print(f"App did not load within {LOAD_TIMEOUT_S} s: {url}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL))
