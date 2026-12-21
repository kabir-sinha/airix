# Methodology

AIRIX follows the two-level structure of a consumer price index: elementary indices per route, then a weighted aggregate. Two indices are published with the same method and weights:

- **AIRIX-21, the headline:** T+21 quotes only. The CPI 2024 Expert Group report (section 3.9) prices domestic air travel 21 days in advance; AIRIX-21 uses the same advance-purchase window.
- **AIRIX, the composite:** all six booking horizons, T+45 to T+1.

**Classification.** Both indices map to COICOP 2018 item 07.3.3.1.2.01 Airfare, under class 07.3.3.1 Passenger transport by air, domestic (CPI 2024 Expert Group report, Annexure 5.2). `GET /api/metadata` returns the classification, the method and the data version.

The figures below come from the demonstration dataset: 62 collection days, 1 July to 31 August 2026.

## 1. Basket

Ten domestic city pairs among the six metro hubs (Delhi, Mumbai, Bengaluru, Hyderabad, Chennai and Kolkata): DEL-BOM, DEL-BLR, BOM-BLR, DEL-CCU, DEL-HYD, BOM-HYD, BLR-HYD, DEL-MAA, BOM-MAA and CCU-BLR, read with their weights from `backend/config/basket.csv` (section 5). On every route, 3 airlines with 2 flights each are quoted at 6 booking horizons: T+45, T+30, T+21, T+15, T+7 and T+1.

## 2. Price specification and collection

The price indexed is the one-way economy fare: the lowest bookable fare, including taxes and mandatory charges, for a fixed flight, horizon and channel.

- **Components.** Total fare = base fare + fuel surcharge + GST + airport charges (`backend/fare_breakdown.py`). GST is 5 % of the airline fare (base fare and fuel surcharge). Airport charges are the origin airport's user development fee and aviation security fee, from `backend/config/airport_charges.csv`. The convenience fee depends on channel and payment method, so it is recorded separately and is not part of the total fare.
- **Fare class.** Each quote is the lowest available economy fare (`fare_class` column).
- **Collection design.** On each collection day *d*, the same flights are quoted for departures on *d* + *h*, for each horizon *h*; the collection date is always *d*.
- **Items.** An item is one route × airline × flight × horizon × channel, priced every day. Flight codes are fixed, so each item is the same product every day.
- **Panel.** `backend/generate_data.py` quotes the 60 flights at 6 horizons through one channel each (airline site or travel agency): 360 items, 22,320 quotes.
- **Collector.** `scraper/collect_fare_lab.py` fills the search form of the bundled booking site (`scraper/mock_site/`), waits for the results and reads one quote per flight, for every route, horizon and collection day. The site serves the same fare model as the panel: the same flights and latent prices, with independent quote noise and the same seat availability (`generate_data.site_fares`, written to `mock_site/fares.js`). Collector quotes form their own channel, `collector`: 360 more items and 22,320 more quotes, cleaned and indexed with the panel. A source gate (`scraper/source_gate.py`) refuses every address outside `scraper/mock_site/` and `http://127.0.0.1` before it is loaded, for navigation and for every request the page makes.

## 3. Quality checks

`backend/clean_data.py` gives every quote a status and a reason.

| Check | Rule | Status | In the index |
|---|---|---|---|
| Duplicate | Same collection date, route, airline, flight, horizon and channel; the first quote is kept | Excluded | No |
| Missing fare | No fare recorded | Imputed | Imputed (section 4) |
| Sold out | No bookable seat at collection time | Imputed | Imputed (section 4) |
| Outlier | Robust z above 5, on past and same-day data (below) | Flagged | Imputed (section 4) |
| None of the above | — | Valid | As quoted |

**Outlier check.** The robust z of a value is (value − median) / (1.4826 × MAD), where MAD is the median absolute deviation, with a floor of 0.01 so that fares repeating exactly never cause a flag. A quote is flagged when |z| > 5.

- *Base week (1–7 July 2026).* Each item's log fare against the median and MAD of its own base-week log fares. These statuses are provisional until the base week is complete and fixed from 7 July.
- *From 8 July: a same-day price-change check against the route's matched items.* For each item, c = log fare today − log fare of its last accepted quote. On each route and day, c is compared with the median and MAD of c over the route's items quoted that day. A movement shared by the route's items is not flagged; a change only one item shows is. A flagged quote is not accepted: the item's next change is measured from its last accepted quote.

Flagged quotes stay in the audit trail with their reason and are imputed in the index.

Of 44,640 quotes, 42,672 are valid (95.6 %), 1,839 imputed (1,390 sold out, 449 missing), 129 flagged (72 in the base week, 57 by the price-change check) and none excluded. The flags include all 63 deliberate entry errors in the panel (a fare multiplied or divided by 3) that were not sold out.

## 4. Elementary index: matched-item Jevons

The base period is 1–7 July 2026. Each item *i* has its own base price *bᵢ*, the geometric mean of its valid base-day quotes; an item needs at least 3. On day *t*, the item relative is *Rᵢ(t)* = *pᵢ(t)* / *bᵢ*, and the route index is 100 times the geometric mean of the relatives of the route's items:

I(r,t) = 100 × ( ∏ Rᵢ(t) )^(1/n)

Each item is compared only with its own base price, so a change in the mix of quotes (a missing T+1 quote, far dearer than a T+45 quote) does not move the index.

**Imputation** (CPI 2024 Expert Group report, section 4.6.4.3). A missing, sold-out or flagged quote takes the item's previous relative times the geometric mean of the day-on-day change of the route's matched items valid on both days:

Rᵢ(t) = Rᵢ(t−1) × ( ∏ⱼ pⱼ(t) / pⱼ(t−1) )^(1/m)

An item is imputed for at most 7 days in a row, then drops out until it is observed again. All 720 items have a base price; 1,930 relatives are imputed and 38 item-days have no relative.

**AIRIX-21.** The same calculation on the T+21 items only: 120 items (10 routes × 6 flights × 2 channels).

`backend/index_math.py` (`item_base_prices`, `item_relatives`, `route_index`); `backend/calculate_index.py`. MoSPI compiles CPI elementary indices with the Jevons formula ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).

## 5. Weights and the basket file

The pipeline reads the basket from `backend/config/basket.csv`: columns `route`, `weight` and an optional `source`. By default it holds the DGCA weights below. Any file with the same columns replaces it, and the pipeline rebuilds every output in one command:

```bash
python pipeline.py --basket my_basket.csv
```

The file is checked before it is installed and again when the index is computed: route codes AAA-BBB, no duplicates, weights above zero summing to 1 within 1e-9, every route present in the data. A data route missing from the basket keeps its route index but is left out of AIRIX and AIRIX-21. `calculate_dgca_weights.py` never overwrites a basket from another source; `python pipeline.py --basket dgca` restores the DGCA basket.

**DGCA weights.** `backend/calculate_dgca_weights.py` sums DGCA passenger traffic in both directions for each city pair over November 2025 to October 2026 and divides by the basket total; Mumbai and Navi Mumbai both count towards Mumbai. Weights are rounded to 6 decimals by the largest remainder and sum to exactly 1. Passengers and weights are kept in `backend/route_weights.csv`.

**Coverage.** The ten routes carry 19.77 % of passenger traffic in the bundled DGCA file for the weight window: 32,639,833 of 165,131,036 passengers, both directions, all city pairs in the file.

**Timing.** Weights from November 2025 to October 2026 are retrospective for a July–August 2026 demonstration. A live deployment fixes the basket before the reference period. Section 9 gives the index with weights from July 2025 to June 2026 instead.

| Route | Passengers | Weight |
|---|---:|---:|
| DEL-BOM | 6,862,123 | 0.210238 |
| DEL-BLR | 4,928,085 | 0.150984 |
| BOM-BLR | 4,189,226 | 0.128347 |
| DEL-HYD | 3,097,990 | 0.094914 |
| DEL-CCU | 2,918,834 | 0.089426 |
| BOM-MAA | 2,220,811 | 0.068040 |
| DEL-MAA | 2,156,724 | 0.066076 |
| BOM-HYD | 2,154,505 | 0.066008 |
| BLR-HYD | 2,079,215 | 0.063702 |
| CCU-BLR | 2,032,320 | 0.062265 |

## 6. Aggregation, contributions and frequencies

AIRIX and AIRIX-21 are Young (Modified Laspeyres) aggregates of the route indices (CPI 2024 Expert Group report, section 4.6.2):

AIRIX(t) = Σ wᵣ × I(r,t), with Σ wᵣ = 1

Nothing is rounded before aggregation. Route *r* contributes wᵣ × (I(r,t) − I(r,t−1)) index points to a daily movement; the contributions sum exactly to the change. On 31 August 2026 AIRIX-21 is 106.7, up 0.5 points on the day, and AIRIX is 105.7, unchanged to one decimal.

**Weekly and monthly values (direct).** Each item's geometric-mean relative over the period, then the route's geometric mean across items, then the Young aggregate. Only complete periods are published: Monday-to-Sunday weeks and calendar months wholly inside the collection period, here 8 weeks and 2 months.

**Monthly short index** (CPI 2024 Expert Group report, section 4.6.1.1). Each route's index for month *m* is its index for month *m* − 1 times the Jevons index of the month-on-month relatives of the items priced in both months:

I(r,m) = I(r,m−1) × ( ∏ᵢ P̄ᵢ(m) / P̄ᵢ(m−1) )^(1/k)

P̄ᵢ(m) is the geometric mean of item *i*'s daily prices (observed or imputed) in month *m*. The first complete month is linked to the base period. AIRIX and AIRIX-21 aggregate the chained route indices (`index_math.short_index_chain`).

| Month | AIRIX-21 direct | AIRIX-21 short index | AIRIX direct | AIRIX short index |
|---|---:|---:|---:|---:|
| July 2026 | 100.95 | 100.95 | 100.77 | 100.77 |
| August 2026 | 104.27 | 104.27 | 103.97 | 103.97 |

With every item priced in both months, the chain and the direct index coincide; they differ when items leave or join. All values, by index, method, frequency and series, are in `backend/index_series.csv`.

**Release calendar and revisions.** The pipeline runs daily at 02:00 and publishes the latest collection day; a weekly value once its Sunday is collected, a monthly value once its last day is collected. Published values are not revised as later data arrive, under a fixed method version and basket: quality checks use only past and same-day data, base prices are fixed once the base week is complete, imputation looks back only, and periods are complete. Values for 1–7 July 2026 are provisional until the base week is complete. A test reruns the pipeline on data cut at 31 July and at 15 August and checks that every earlier daily, weekly and monthly value (AIRIX, AIRIX-21, every route) is identical to the full run. A change of method changes the method version in the data-version stamp, and a change of basket changes the basket's SHA-256.

## 7. Lead-time measures and sold-out rate

On the latest collection day, for each route (`lead_time_measures` in `backend/calculate_index.py`):

- **Lead-time elasticity:** the least-squares slope of log fare on log days to departure. −0.18 means a 1 % shorter lead time goes with a fare about 0.18 % higher. It runs from −0.193 (DEL-CCU) to −0.156 (BOM-HYD).
- **Premiums over T+45:** each T+1 (or T+21) quote is paired with the T+45 quote of the same airline, flight and channel; the premium is the geometric mean of the fare ratios over all the route's pairs, minus 1. The T+1 premium runs from 80 % to 115 %, the T+21 premium from 13 % to 20 %.
- **T+21 fare:** the geometric mean of the route's valid T+21 quotes.

The daily sold-out rate is the share of a route's recorded quotes that were sold out (`GET /api/sold-out`); it averages 3.1 %.

## 8. Downloads

`GET /api/download/series` (All-India) and `GET /api/download/routes` (route indices), with `freq` = `daily`, `weekly` or `monthly` and `format` = `csv` or `json`, return both indices and both monthly methods in long form: `index`, `method`, `freq`, `period_start`, `period_end`, `series`, `value` (6 decimals). Each carries a data-version stamp: the data as-of date, the SHA-256 of `backend/fares_cleaned.csv`, the SHA-256 of the basket file `backend/config/basket.csv` and the method version (`1.1`), so rebuilding the same data with the same basket gives byte-identical files. In CSV the stamp is in two leading `#` lines; in JSON it is the `data_version` object. The same files are in the published snapshot (`frontend/public/snapshot/download-*`).

## 9. Validation

**Recovery test.** `backend/backtest_index.py` compares the daily AIRIX with the simulated true index (data source `simulated_true_index`): each route's common price movement, base 1–7 July 2026 = 100, weighted like AIRIX. Over 62 days, in index points:

| Index | MAE | RMSE | Largest error | Bias |
|---|---:|---:|---:|---:|
| AIRIX-21, headline (120 matched items) | 0.43 | 0.53 | 1.20 | 0.21 |
| AIRIX, composite (720 matched items) | 0.14 | 0.20 | 0.57 | −0.03 |

The headline uses the T+21 quotes only (120 matched items, the advance-purchase window of CPI 2024, section 3.9) for comparability; the composite uses all 720 for precision. The recovery test compares against the demonstration model's own true index.

A monthly external series can be passed with `--reference` and `--label` (columns `month` or `date`, `route` or `All-India`, `value`); both series are rebased to their first common month.

**Method comparison.** `backend/method_comparison.py` runs the panel model 200 times per scenario and scores the v1.0 method (one pooled base per route, sold-out and outlier quotes kept, rounding before aggregation) and the current method against the true AIRIX (`backend/method_comparison.json`):

| Scenario | MAE, v1.0 → current | RMSE | Bias | Day-to-day noise | Flagged quotes per run |
|---|---|---|---|---|---|
| Base | 0.41 → 0.23 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.35 | 95 |
| Sold-out probability doubled | 0.41 → 0.24 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.36 | 93 |
| Quote noise doubled | 0.55 → 0.44 | 0.68 → 0.54 | −0.01 → 0.00 | 0.91 → 0.71 | 101 |
| 20 % of T+1 and T+7 quotes missing | 0.61 → 0.25 | 0.77 → 0.31 | −0.05 → 0.00 | 1.01 → 0.38 | 93 |

Figures other than flag counts are in index points; day-to-day noise is the root mean square error of the day-on-day change.

**Sensitivity.** On 31 August 2026, by elementary formula and weights (`backend/sensitivity.json`, `GET /api/sensitivity`):

| Variant | AIRIX-21 | AIRIX |
|---|---:|---:|
| Jevons, basket weights (published) | 106.67 | 105.65 |
| Dutot, basket weights | 106.83 | 105.71 |
| Carli, basket weights | 106.83 | 105.80 |
| Jevons, equal weights | 104.20 | 103.28 |
| Jevons, weights from Jul 2025–Jun 2026 (available before the base week) | 106.51 | 105.49 |
| Jevons, basket weights, without the collector channel | 106.79 | 105.67 |

Dutot is the ratio of summed prices to summed base prices; Carli the arithmetic mean of relatives. The July 2025 to June 2026 weights come from the same DGCA file by the same method. Without the collector channel, the quote statuses are kept and the imputation and indices are computed again from the panel's 360 items.

**Official CPI series.** The Method page shows the official CPI (Base 2024 = 100) All India Airfare index (07.3.3.1.2.01) for the latest five months: Rural, Urban and Combined, with the Combined change on the previous month computed by AIRIX. The file in `backend/data_official/` is saved unchanged by `backend/fetch_cpi_official.py` (source in `SOURCE.md` there); the dashboard downloads nothing. AIRIX's figures are demonstration data, so the two are not compared as levels.

## 10. Production data path

Under the Bharatiya Vayuyan Niyam, 2026, Rule 192 (notified by the Ministry of Civil Aviation on 31 October 2026, in force from 1 January 2027), Indian scheduled airlines submit their tariffs to DGCA and airlines must show the fare break-up when tickets are sold; MoSPI collects statistics under the Collection of Statistics Act, 2008. AIRIX accepts such filed tariffs through its filed-tariff adapter (`backend/adapters/filed_tariffs.py`) in the documented schema: carrier, flight, route, departure_date, fare_class, base_fare, gst, airport_charges, total_fare, filed_on. The adapter checks every row (totals equal the parts, dates parse, routes are in the basket, the booking horizon is a standard one, the filing date is in the collection period), rejects bad rows with their reasons and converts the rest to the quote schema before the quality checks: `python pipeline.py --source filed-tariffs FILE`.

## 11. Schedule

`backend/pipeline.py` runs the seven stages once; `backend/scheduler.py` runs it daily at 02:00. Each run is stored as a dated snapshot, and the last stage writes the API responses and downloads to `frontend/public/snapshot/`, which the dashboard uses when the live API is unavailable and which the static site on GitHub Pages reads alone.

## 12. Limitations

- The fares are demonstration data, not market prices.
- The collector reads the same simulated prices as the panel, so it is not an independent source.
- The recovery test is against the demonstration model's own true index, not an outside measure of airfares.
- The weights are retrospective: their window (November 2025 to October 2026) ends after the period the index covers.
