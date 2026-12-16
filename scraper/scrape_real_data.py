"""
scrape_real_data.py
Collector for the bundled booking site in scraper/mock_site/. For each
collection day, route and booking horizon it fills the search form,
submits it, waits for the results to load and extracts one quote per
flight, split into components with backend/fare_breakdown.py. The quotes
are written to backend/fares_scraped.csv as channel "collector", and
clean_data.py merges them into the panel as their own matched items.

The bundled site serves the same fare model as the demonstration data
(backend/generate_data.py writes its quotes to mock_site/fares.js), with
the collection date passed as `asof`.

Source gate: every navigation and every request the page makes is checked
by source_gate.check_source(); only files inside scraper/mock_site/ and
http://127.0.0.1 are allowed, and anything else raises before it is loaded.

Collection safeguards: one fixed User-Agent that names the project, a
randomised delay between searches, and a fresh browser context (cookies
and storage) per route. With --workers N, routes are split across N
processes, each with its own browser.

    python scrape_real_data.py [--workers N] [--base-url URL]
"""

import argparse
import csv
import os
import random
import sys
import time
from datetime import date, timedelta
from multiprocessing import get_context
from pathlib import Path
from urllib.parse import urlencode

from source_gate import SourceNotAllowed, check_source, is_allowed

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND = SCRIPT_DIR.parent / "backend"
sys.path.insert(0, str(BACKEND))
from fare_breakdown import convenience_fee, split_total_fare  # noqa: E402

MOCK_SITE_URL = (SCRIPT_DIR / "mock_site" / "index.html").as_uri()
OUTPUT_FILE = BACKEND / "fares_scraped.csv"
ROUND_DATES_FILE = BACKEND / "round_dates.csv"
CHANNEL = "collector"
SITE_CHANNEL_FEE = "OTA"       # the bundled site is a travel-agency site: its convenience fee

ROUTES = [
    ("DEL", "BOM"), ("DEL", "BLR"), ("BOM", "BLR"), ("DEL", "CCU"), ("DEL", "HYD"),
    ("BOM", "HYD"), ("BLR", "HYD"), ("DEL", "MAA"), ("BOM", "MAA"), ("CCU", "BLR"),
]
HORIZONS = [45, 30, 21, 15, 7, 1]                # days before departure
DELAY_RANGE_SECONDS = (1.0, 2.5)                 # randomised pause between searches
USER_AGENT = "AIRIX-research-scraper/1.0 (+https://github.com/kabir-sinha/airix)"

COLUMNS = [
    "collection_time", "route", "airline", "flight", "channel", "departure_date", "booking_horizon",
    "cabin", "fare_class", "base_fare", "fuel_surcharge", "gst", "airport_charges", "total_fare",
    "convenience_fee", "availability",
]


def collection_days(path=ROUND_DATES_FILE):
    with open(path, newline="") as f:
        return [row["date"] for row in csv.DictReader(f)]


def search_url(base_url, asof):
    """The search page for one collection date; checked by the source gate."""
    return check_source(f"{base_url}?{urlencode({'asof': asof})}")


def parse_card(card_text_airline, card_text_fare, sold_out, origin):
    airline, _, flight = card_text_airline.partition(" · ")
    fare = int(card_text_fare.replace("₹", "").replace(",", ""))
    return airline, flight, fare, "Sold Out" if sold_out else "Available", split_total_fare(fare, origin)


def scrape_one_search(page, base_url, origin, destination, asof, days_out):
    departure_date = (date.fromisoformat(asof) + timedelta(days=days_out)).isoformat()
    page.goto(search_url(base_url, asof))
    page.select_option("#from", origin)
    page.select_option("#to", destination)
    page.fill("#date", departure_date)
    page.click("button[type='submit']")
    page.wait_for_url("**/results.html*")
    check_source(page.url)
    page.wait_for_selector("[data-testid='flight-card']", timeout=5000)

    results = []
    for card in page.query_selector_all("[data-testid='flight-card']"):
        airline, flight, fare, availability, components = parse_card(
            card.query_selector("[data-testid='airline-name']").inner_text(),
            card.query_selector("[data-testid='fare-price']").inner_text(),
            card.query_selector("[data-testid='sold-out']") is not None,
            origin,
        )
        results.append({
            "collection_time": asof,
            "route": f"{origin}-{destination}",
            "airline": airline,
            "flight": flight,
            "channel": CHANNEL,
            "departure_date": departure_date,
            "booking_horizon": f"T+{days_out}",
            "cabin": "Economy",
            "fare_class": "Lowest available economy",
            **components,
            "total_fare": fare,
            "convenience_fee": convenience_fee(SITE_CHANNEL_FEE),
            "availability": availability,
        })
    return results


def collect_routes(routes, days, base_url, delay_range):
    """One browser; a fresh context per route; every request passes the source gate."""
    from playwright.sync_api import sync_playwright

    check_source(base_url)
    rows, blocked = [], []

    def gate(route):
        if is_allowed(route.request.url):
            route.continue_()
        else:
            blocked.append(route.request.url)
            route.abort("blockedbyclient")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for origin, destination in routes:
            context = browser.new_context(user_agent=USER_AGENT)
            context.route("**/*", gate)
            page = context.new_page()
            for asof in days:
                for days_out in HORIZONS:
                    rows.extend(scrape_one_search(page, base_url, origin, destination, asof, days_out))
                    if blocked:
                        raise SourceNotAllowed(f"the page requested a blocked address: {blocked[0]!r}")
                    time.sleep(random.uniform(*delay_range))
            print(f"  {origin}-{destination}: {len(days)} days x {len(HORIZONS)} horizons collected", flush=True)
            context.close()
        browser.close()
    return rows


def _worker(args):
    return collect_routes(*args)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect quotes from the bundled booking site.")
    parser.add_argument("--workers", type=int, default=1, help="processes, each with its own browser")
    parser.add_argument("--base-url", default=MOCK_SITE_URL, help="the bundled site's search page")
    args = parser.parse_args(argv)
    check_source(args.base_url)

    days = collection_days()
    workers = max(1, min(args.workers, len(ROUTES)))
    batches = [(ROUTES[k::workers], days, args.base_url, DELAY_RANGE_SECONDS) for k in range(workers)]
    print(f"Collecting {len(ROUTES)} routes x {len(days)} days x {len(HORIZONS)} horizons "
          f"with {workers} worker(s)...", flush=True)
    if workers == 1:
        results = [_worker(batches[0])]
    else:
        with get_context("spawn").Pool(workers) as pool:
            results = pool.map(_worker, batches)

    rows = [row for batch in results for row in batch]
    order = {f"T+{h}": k for k, h in enumerate(HORIZONS)}
    rows.sort(key=lambda r: (r["collection_time"], r["route"], order[r["booking_horizon"]], r["airline"], r["flight"]))
    with open(OUTPUT_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Done. Collected {len(rows)} quotes. Saved to: backend/{OUTPUT_FILE.name}")


if __name__ == "__main__":
    os.chdir(SCRIPT_DIR)
    main()
