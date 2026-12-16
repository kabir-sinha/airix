"""
test_collector.py
The collector (scraper/): its source gate, which allows only the bundled
booking site; the merge of its quotes into the panel as channel
"collector"; and the site's quotes, which come from the generator's model.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parent
SCRAPER = BACKEND.parent / "scraper"
sys.path.insert(0, str(SCRAPER))

import scrape_real_data as collector  # noqa: E402
from source_gate import MOCK_SITE_DIR, SourceNotAllowed, check_source  # noqa: E402

from clean_data import COLLECTOR_CHANNEL, clean, merge_collector  # noqa: E402
import generate_data  # noqa: E402

SITE = Path(MOCK_SITE_DIR)


# ---- source gate ----

@pytest.mark.parametrize("url", [
    (SITE / "index.html").as_uri(),
    (SITE / "results.html").as_uri() + "?from=DEL&to=BOM&date=2026-07-22&asof=2026-07-01",
    (SITE / "fares.js").as_uri(),
    "http://127.0.0.1/index.html",
    "http://127.0.0.1:8765/results.html?from=DEL",
    "HTTP://127.0.0.1/index.html",
])
def test_the_bundled_site_is_allowed(url):
    assert check_source(url) == url


@pytest.mark.parametrize("url", [
    "https://www.example.com/",
    "http://example.com/",
    "https://127.0.0.1/",
    "http://localhost/",
    "http://127.0.0.2/",
    "http://[::1]/",
    "http://127.0.0.1.example.com/",
    "http://127.0.0.1@example.com/",
    "http://user:pass@127.0.0.1/",
    "http://127.0.0.1:99999/",
    "ftp://127.0.0.1/",
    "data:text/html,hello",
    "javascript:alert(1)",
    "file:///etc/hosts",
    (SITE.parent / "scrape_real_data.py").as_uri(),
    (SITE / ".." / "source_gate.py").as_uri(),
    "file://example.com" + str(SITE / "index.html"),
    "",
    "index.html",
])
def test_everything_else_is_refused(url):
    with pytest.raises(SourceNotAllowed):
        check_source(url)


def test_a_symlink_out_of_the_site_is_refused(tmp_path):
    link = SITE / "_test_link"
    try:
        link.symlink_to(tmp_path)
        with pytest.raises(SourceNotAllowed):
            check_source((link / "x.html").as_uri())
    finally:
        link.unlink(missing_ok=True)


class FakePage:
    """Records navigation; stands in for a browser page."""
    def __init__(self, result_url):
        self.calls, self.url = [], result_url

    def goto(self, url):
        self.calls.append(("goto", url))

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append((name, args))

    def query_selector_all(self, selector):
        return []


def test_the_gate_raises_before_any_navigation():
    page = FakePage((SITE / "results.html").as_uri())
    with pytest.raises(SourceNotAllowed):
        collector.scrape_one_search(page, "https://example.com/index.html", "DEL", "BOM", "2026-07-01", 21)
    assert page.calls == []


def test_a_redirect_away_from_the_site_is_refused():
    page = FakePage("https://example.com/results.html")
    with pytest.raises(SourceNotAllowed):
        collector.scrape_one_search(page, collector.MOCK_SITE_URL, "DEL", "BOM", "2026-07-01", 21)
    assert page.calls[0][0] == "goto"
    assert not any(name == "query_selector_all" for name, _ in page.calls)


def test_the_collector_refuses_a_disallowed_base_url_before_starting():
    with pytest.raises(SourceNotAllowed):
        collector.main(["--base-url", "https://example.com/"])


def test_a_search_url_carries_the_collection_date():
    url = collector.search_url(collector.MOCK_SITE_URL, "2026-07-01")
    assert url.endswith("index.html?asof=2026-07-01")


def test_a_card_is_parsed_into_a_quote():
    airline, flight, fare, availability, parts = collector.parse_card("Air India · AI769", "₹3,490", False, "DEL")
    assert (airline, flight, fare, availability) == ("Air India", "AI769", 3490, "Available")
    assert sum(parts.values()) == 3490
    assert collector.parse_card("IndiGo · 6E742", "₹9,010", True, "DEL")[3] == "Sold Out"


def test_collector_routes_and_horizons_are_the_basket():
    assert [f"{a}-{b}" for a, b in collector.ROUTES] == generate_data.ROUTES
    assert collector.HORIZONS == generate_data.HORIZONS


# ---- the site's quotes come from the generator's model ----

def test_the_site_serves_the_generators_model(tmp_path):
    sim = generate_data.simulate()
    generate_data.write_site_fares(sim, tmp_path / "fares.js")
    assert (tmp_path / "fares.js").read_text() == (SITE / "fares.js").read_text()


def test_site_quotes_share_latent_prices_and_availability_with_the_panel():
    import numpy as np
    sim = generate_data.simulate()
    site = generate_data.site_fares(sim)
    log_ratio = np.log(site) - sim.latent_log
    assert abs(log_ratio.mean()) < 0.01 and 0.035 < log_ratio.std() < 0.045   # quote noise sd 4 %
    table = generate_data.site_table(sim, site)
    first = sim.items.iloc[0]
    quote = table[sim.days[0].isoformat()][first.route][str(first.horizon)][0]
    assert quote == [first.airline, first.flight, int(site[0, 0]), int(sim.sold_out[0, 0])]


# ---- merge into the panel ----

def panel_and_collected():
    panel = pd.DataFrame({
        "record_id": [1, 2], "collection_round": [1, 2],
        "collection_time": ["2026-07-01", "2026-07-02"], "route": "DEL-BOM", "airline": "IndiGo",
        "flight": "6E742", "channel": "OTA", "departure_date": ["2026-07-22", "2026-07-23"],
        "booking_horizon": "T+21", "cabin": "Economy", "fare_class": "Lowest available economy",
        "base_fare": 3000.0, "fuel_surcharge": 333.0, "gst": 167.0, "airport_charges": 376.0,
        "total_fare": 3876.0, "convenience_fee": 350, "availability": "Available",
    })
    collected = panel.drop(columns=["record_id", "collection_round"]).assign(channel=COLLECTOR_CHANNEL)
    dates = pd.DataFrame({"collection_round": [1, 2], "date": ["2026-07-01", "2026-07-02"]})
    return panel, collected, dates


def test_collector_quotes_join_as_their_own_matched_items():
    panel, collected, dates = panel_and_collected()
    merged = merge_collector(panel, collected, dates)
    assert len(merged) == 4 and merged["record_id"].tolist() == [1, 2, 3, 4]
    assert merged.loc[2:, "collection_round"].tolist() == [1, 2]
    assert merged.loc[2:, "channel"].eq(COLLECTOR_CHANNEL).all()
    cleaned = clean(merged)
    assert (cleaned["quality_status"] == "Valid").all()      # not duplicates: the channel differs


@pytest.mark.parametrize("change, message", [
    (lambda c: c.drop(columns=["gst"]), "columns differ"),
    (lambda c: c.assign(source="x"), "columns differ"),
    (lambda c: c.assign(channel="OTA"), "channel"),
    (lambda c: c.assign(collection_time="2026-09-30"), "outside the collection period"),
])
def test_a_bad_collector_file_is_refused(change, message):
    panel, collected, dates = panel_and_collected()
    with pytest.raises(ValueError, match=message):
        merge_collector(panel, change(collected), dates)


def test_the_published_collector_file_covers_every_route_day_and_horizon():
    scraped = pd.read_csv(BACKEND / "fares_scraped.csv")
    assert (scraped["channel"] == COLLECTOR_CHANNEL).all()
    days = pd.read_csv(BACKEND / "round_dates.csv")["date"]
    counts = scraped.groupby(["collection_time", "route", "booking_horizon"]).size()
    assert len(counts) == len(days) * 10 * 6 and (counts == 6).all()
