"""
scrape_real_data.py
Playwright scraper for the bundled booking site in scraper/mock_site/. It
fills the search form, submits it, waits for the results to load and
extracts structured fare observations, split into components with
backend/fare_breakdown.py.

Collection safeguards: one fixed User-Agent that names the project, a
randomised delay between searches, and a fresh browser context (cookies
and storage) per route.
"""

import time
import csv
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(SCRIPT_DIR, "..", "backend"))
from fare_breakdown import split_total_fare  # noqa: E402

MOCK_SITE_URL = f"file://{os.path.join(SCRIPT_DIR, 'mock_site', 'index.html')}"
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "..", "backend", "fares_scraped.csv")

ROUTES = [("DEL", "BOM"), ("DEL", "BLR")]
HORIZONS = [45, 30, 15, 7, 1]                # days before departure
DELAY_RANGE_SECONDS = (1.0, 2.5)             # randomised pause between searches

USER_AGENT = "AIRIX-research-scraper/1.0 (+https://github.com/kabir-sinha/airix)"


def scrape_one_search(page, origin, destination, days_out):
    departure_date = (datetime.now(timezone.utc) + timedelta(days=days_out)).strftime("%Y-%m-%d")

    page.goto(MOCK_SITE_URL)
    page.select_option("#from", origin)
    page.select_option("#to", destination)
    page.fill("#date", departure_date)
    page.click("button[type='submit']")
    page.wait_for_url("**/results.html*")
    page.wait_for_selector("[data-testid='flight-card']", timeout=5000)

    cards = page.query_selector_all("[data-testid='flight-card']")
    results = []
    for card in cards:
        airline_text = card.query_selector("[data-testid='airline-name']").inner_text()
        airline_name = airline_text.split(" · ")[0]
        flight_code = airline_text.split(" · ")[1] if " · " in airline_text else ""
        fare_text = card.query_selector("[data-testid='fare-price']").inner_text()
        fare = int(fare_text.replace("₹", "").replace(",", ""))
        components = split_total_fare(fare)

        results.append({
            "route": f"{origin}-{destination}",
            "airline": airline_name,
            "flight": flight_code,
            "departure_date": departure_date,
            "collection_time": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "booking_horizon": f"T+{days_out}",
            "cabin": "Economy",
            "base_fare": components["base_fare"],
            "fuel_surcharge": components["fuel_surcharge"],
            "udf": components["udf"],
            "convenience_fee": components["convenience_fee"],
            "gst": components["gst"],
            "total_fare": fare,
            "availability": "Available",
            "source": "Scraped (technical demo site)",
            "quality_status": "Valid",
        })
    return results


def main():
    all_rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for origin, destination in ROUTES:
            # A fresh context per route: no cookies or storage carry over
            # between routes.
            context = browser.new_context(user_agent=USER_AGENT)
            page = context.new_page()

            for days_out in HORIZONS:
                print(f"Scraping {origin}-{destination} at T+{days_out}...")
                rows = scrape_one_search(page, origin, destination, days_out)
                all_rows.extend(rows)
                print(f"  -> collected {len(rows)} fare observations")
                time.sleep(random.uniform(*DELAY_RANGE_SECONDS))

            context.close()

        browser.close()

    with open(OUTPUT_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"\nDone. Scraped {len(all_rows)} total fare observations.")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
