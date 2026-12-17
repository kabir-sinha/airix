"""
Shared helpers for the browser checks of the static site (frontend/out).

Serve the export under /airix first, for example from a folder holding a
link named airix to frontend/out: python3 -m http.server 8790. Then run a
check with the scraper's Playwright, e.g.
    PLAYWRIGHT_BROWSERS_PATH=scraper/.browsers scraper/.venv/bin/python \\
        frontend/e2e/infotip.py http://127.0.0.1:8790/airix
"""

import sys
import traceback

from playwright.sync_api import sync_playwright

ROUTES = ["BLR-HYD", "BOM-BLR", "BOM-HYD", "BOM-MAA", "CCU-BLR",
          "DEL-BLR", "DEL-BOM", "DEL-CCU", "DEL-HYD", "DEL-MAA"]
PAGES = ["/", "/routes/", *[f"/routes/{r}/" for r in ROUTES], "/booking-window/", "/data-quality/",
         "/method/", "/data/", "/glossary/", "/about/", "/privacy/", "/lead-time/", "/validation/", "/404.html"]


def base_url():
    if len(sys.argv) < 2:
        sys.exit("usage: <check>.py BASE_URL (the static site, e.g. http://127.0.0.1:8790/airix)")
    return sys.argv[1].rstrip("/")


def run(tests):
    """Runs each test(browser, base) and reports; exits 1 if any fails."""
    base = base_url()
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for test in tests:
            try:
                test(browser, base)
                print(f"pass  {test.__name__}")
            except Exception:  # noqa: BLE001 - report every failure, then carry on
                failed += 1
                print(f"FAIL  {test.__name__}")
                traceback.print_exc(limit=2)
        browser.close()
    print(f"{len(tests) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
