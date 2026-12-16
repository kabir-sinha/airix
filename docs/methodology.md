# Methodology

AIRIX follows the two-level structure of a consumer price index: elementary indices per route, then a weighted aggregate. Two indices are published with the same method and weights:

- **AIRIX-21, the headline:** T+21 quotes only. The CPI 2024 Expert Group report (section 3.9) prices domestic air travel 21 days in advance; AIRIX-21 follows the same advance-purchase window.
- **AIRIX, the composite:** all six booking horizons, T+45 to T+1.

**Classification.** Both indices map to COICOP 2018 item 07.3.3.1.2.01 Airfare, under class 07.3.3.1 Passenger transport by air, domestic (CPI 2024 Expert Group report, Annexure 5.2). `GET /api/metadata` returns the classification, the method and the data version.

## 1. Basket

Ten domestic city pairs: DEL-BOM, DEL-BLR, BOM-BLR, DEL-CCU, DEL-HYD, BOM-HYD, BLR-HYD, DEL-MAA, BOM-MAA and CCU-BLR. The routes and their weights are read from one file, `backend/config/basket.csv` (section 5). Each day, fares are recorded for 3 airlines with 2 flights each at 6 booking horizons (T+45, T+30, T+21, T+15, T+7, T+1) on every route.

## 2. Price specification and collection design

The price indexed is the one-way economy fare: the lowest bookable fare, including taxes and mandatory charges, for a fixed flight, horizon and booking channel.

- **Components.** Total fare = base fare + fuel surcharge + GST + airport charges (`backend/fare_breakdown.py`). GST is 5 % of the airline fare (base fare and fuel surcharge), the rate for economy-class air travel (PIB GST FAQ, September 2025). Airport charges are the user development fee and aviation security fee of the origin airport, read from `backend/config/airport_charges.csv`, which holds demonstration values. The convenience fee depends on the channel and payment method, so it is not a mandatory charge: it is recorded separately and is not part of the total fare.
- **Fare class.** Each quote is the lowest available economy fare (`fare_class` column).
- **Collection design.** On each collection day *d*, the same flights are quoted for departures on *d* + *h*, for each horizon *h*. The collection date is always *d*. The demonstration data cover 62 days, 1 July to 31 August 2026 (`backend/generate_data.py`).
- **Items.** An item is one route × airline × flight × horizon × channel: 360 items, each priced every day. Flight codes are fixed, and the channel (airline site or travel agency) is fixed per item, so each item is the same product every day.

## 3. Quality checks

`backend/clean_data.py` gives every quote a status and a reason.

| Check | Rule | Status | In the index |
|---|---|---|---|
| Duplicate | Same collection date, route, airline, flight, horizon and channel; the first quote is kept | Excluded | No |
| Missing fare | No fare recorded | Imputed | Imputed (section 4) |
| Sold out | No bookable seat at collection time | Imputed | Imputed (section 4) |
| Outlier | Base week: the fare against the item's other base-week fares. From the 8th day: the fare's change since the item's last accepted quote against the same-day changes of the route's other items. Robust z above 5 in absolute value | Flagged | Imputed (section 4) |
| None of the above | — | Valid | As quoted |

**Outlier check.** It uses only data from the quote's own day and earlier, so a later quote never changes an earlier status. The robust z of a value is (value − median) / (1.4826 × MAD), where MAD is the median absolute deviation; a quote is flagged when |z| > 5.

- *Base week (1–7 July 2026).* Each item's log fare is compared with the median and MAD of its own base-week log fares. Until the base week is complete, these statuses are provisional; from 7 July they are fixed.
- *From 8 July: a same-day price-change check against the route's matched items.* For each item, the change c = log fare today − log fare of the item's last accepted quote. On each route and day, c is compared with the median and MAD of c over the route's items quoted that day. The MAD has a floor of 0.01, so fares that repeat exactly never cause a flag. A movement shared by the route's items, such as a route-wide fare rise, is not flagged; a change that only one item shows is. A flagged quote is not accepted: the item's next change is measured from its last accepted quote, and the flagged quote is imputed like a missing one.

Flagged quotes stay in the audit trail with their reason but do not enter the index.

In the demonstration data, 21,083 of 22,320 quotes are valid, 1,144 are imputed (695 sold out, 449 missing), 93 are flagged as outliers (36 in the base week, 57 by the price-change check) and none are duplicates. The flags include all 63 deliberate entry errors in the data (a fare multiplied or divided by 3) that were not sold out or missing.

## 4. Elementary index: matched-item Jevons

The base period is 1–7 July 2026. Each item *i* has its own base price *bᵢ*, the geometric mean of its valid quotes on the base days. An item needs at least 3 valid base days; otherwise it is left out of the index. On day *t*, the item relative is *Rᵢ(t)* = *pᵢ(t)* / *bᵢ*, and the route index is the geometric mean of the relatives of the route's items, times 100:

I(r,t) = 100 × ( ∏ Rᵢ(t) )^(1/n)

Because every item is compared only with its own base price, a change in the mix of quotes (for example a missing T+1 quote, which is far dearer than a T+45 quote) does not move the index.

**Imputation.** A quote that is missing, sold out or flagged is imputed as set out in the CPI 2024 Expert Group report, section 4.6.4.3: the item's previous relative times the geometric mean of the day-on-day change of the matched items observed on that route on both days,

Rᵢ(t) = Rᵢ(t−1) × ( ∏ⱼ pⱼ(t) / pⱼ(t−1) )^(1/m)

over the *m* items *j* of the route that are valid on days *t* − 1 and *t*. An item is imputed for at most 7 days in a row; after that it drops out of the index until it is observed again, when its relative is again taken against its base price.

In the demonstration data, all 360 items have a base price, 1,210 relatives are imputed, and 27 item-days have no relative because the 7-day limit was reached.

**AIRIX-21.** The same calculation on the 60 T+21 items only (10 routes × 3 airlines × 2 flights): their own base prices, relatives and imputation from the matched T+21 items of the route.

`backend/index_math.py` (`item_base_prices`, `item_relatives`, `route_index`); `backend/calculate_index.py`. MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).

## 5. Weights and the basket file

The pipeline reads the basket from `backend/config/basket.csv`, with columns `route`, `weight` and an optional `source`. By default the file is produced from DGCA traffic, as below. A basket given by the PSD, or any other file with the same columns, replaces it, and the pipeline rebuilds every output in one command:

```bash
python pipeline.py --basket psd_basket.csv
```

The file is checked before it is installed and again when the index is computed: route codes in the form AAA-BBB, no duplicate routes, weights that are numbers above zero and sum to 1 within 1e-9, and every route present in the fare data. A route in the data but not in the basket keeps its route index but is left out of AIRIX and AIRIX-21. `calculate_dgca_weights.py` never overwrites a basket from another source; `python pipeline.py --basket dgca` restores the DGCA basket.

**DGCA weights.** `backend/calculate_dgca_weights.py` sums DGCA passenger traffic in both directions for each city pair over November 2025 to October 2026, and divides by the basket total. From January 2026 the source reports Mumbai and Navi Mumbai airports separately; both count towards Mumbai. The weights are rounded to 6 decimal places by the largest remainder, so they sum to exactly 1. The passengers and weights are kept in `backend/route_weights.csv` for audit.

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

## 6. Aggregate index, contributions and frequencies

AIRIX and AIRIX-21 are Young (Modified Laspeyres) aggregates of the route indices (CPI 2024 Expert Group report, section 4.6.2):

AIRIX(t) = Σ wᵣ × I(r,t), with Σ wᵣ = 1

Nothing is rounded before aggregation. The contribution of route *r* to a daily movement is wᵣ × (I(r,t) − I(r,t−1)), in index points; the contributions sum exactly to the change in AIRIX. On 31 August 2026 AIRIX-21 is 106.8, a change of −0.2 points on the previous day, and the composite AIRIX is 105.7, a change of −0.1 points.

**Weekly and monthly values (direct).** For each item, the geometric mean of its daily relatives over the period; the route index is 100 times the geometric mean of these across the route's items; AIRIX is their Young aggregate. Only complete periods are published: weeks from Monday to Sunday and calendar months that lie wholly inside the collection period. The demonstration data give 8 weeks (6 July to 30 August) and 2 months.

**Monthly short index.** As in the CPI 2024 Expert Group report, section 4.6.1.1: each route's index for month *m* is its index for month *m* − 1 times the Jevons index of the month-on-month relatives of the items priced in both months,

I(r,m) = I(r,m−1) × ( ∏ᵢ P̄ᵢ(m) / P̄ᵢ(m−1) )^(1/k)

where P̄ᵢ(m) is the geometric mean of item *i*'s daily prices (observed or imputed) in month *m* and the product runs over the *k* items priced in both months. The first complete month is linked to the base period, where every item's relative is 1. AIRIX and AIRIX-21 are the Young aggregates of the chained route indices. Complete months only (`index_math.short_index_chain`).

| Month | AIRIX-21 direct | AIRIX-21 short index | AIRIX direct | AIRIX short index |
|---|---:|---:|---:|---:|
| July 2026 | 101.09 | 101.09 | 100.85 | 100.85 |
| August 2026 | 104.44 | 104.44 | 103.99 | 103.99 |

The two methods agree here because every item is priced in both months: with a fixed set of items the Jevons chain and the direct index are the same. They differ when items leave or join between months.

All values, by index, method, frequency and series (a route or All-India), are in `backend/index_series.csv`.

**Release calendar and revisions.** The pipeline runs daily at 02:00 and publishes the latest collection day. A weekly value is published once its Sunday has been collected, and a monthly value once the last day of the month has been collected. Every published value is final when published: each value depends only on quotes collected up to its own date. The quality checks use only past and same-day data (section 3), the item base prices are fixed once the base week is complete, imputation looks back only, and weekly and monthly values cover complete periods only. The one exception is the base week: values for 1–7 July 2026 are provisional until the base week is complete, and fixed from then on. A test reruns the pipeline on data cut at 31 July and at 15 August and checks that every daily, weekly and monthly value for earlier dates (AIRIX, AIRIX-21 and every route) is identical to the full run. A change of method is announced and changes the method version in the data-version stamp.

## 7. Lead-time measures and sold-out rate

On the latest collection day, for each route (`backend/calculate_index.py`, `lead_time_measures`):

- **Lead-time elasticity:** the least-squares slope of log fare on log days to departure, over the route's valid quotes. −0.18 means a 1 % shorter lead time goes with a fare about 0.18 % higher. Across routes it runs from −0.191 (DEL-CCU) to −0.154 (BOM-HYD).
- **Premiums over T+45:** for the same flights, the geometric mean of the ratio of the T+1 (or T+21) fare to the T+45 fare, minus 1, in %. The T+1 premium runs from 82 % to 110 % and the T+21 premium from 10 % to 22 %.
- **T+21 fare:** the geometric mean of the route's valid T+21 quotes.

The daily sold-out rate of each route is the share of its recorded quotes that were sold out (`backend/soldout_rate_daily.csv`, `GET /api/sold-out`); it averages 3.2 % in the demonstration data.

## 8. Downloads

`GET /api/download/series` (All-India) and `GET /api/download/routes` (route indices), with `freq` = `daily`, `weekly` or `monthly` and `format` = `csv` or `json`, return both indices and both monthly methods in long form: `index`, `method`, `freq`, `period_start`, `period_end`, `series`, `value` (6 decimals). Each carries a data-version stamp: the data as-of date (the last collection day), the SHA-256 of `backend/fares_cleaned.csv` and the method version (`1.1`), with no time, host, user or path, so rebuilding the same data gives byte-identical files. In CSV the stamp is in two leading comment lines starting with `#`; in JSON it is the `data_version` object. The same files are written to the published snapshot (`frontend/public/snapshot/download-*.csv` and `.json`).

## 9. Validation and schedule

**Recovery test.** `backend/backtest_index.py` compares the daily AIRIX with the simulated true index of the demonstration data (data source `simulated_true_index`): each route's common price movement, base 1–7 July 2026 = 100, weighted like AIRIX. Over 62 days: MAE 0.22 points, RMSE 0.26 points, bias +0.02 points. A monthly external series can be passed with `--reference` and `--label`: DGCA monthly average-fare data, as named in SIH26056, or the CPI 2024 Airfare item index (07.3.3.1.2.01). Its schema is one row per month and series, with columns `month` (YYYY-MM) or `date`, `route` (a basket route or `All-India`) and `value` (a fare or an index). Both series are rebased to their first common month before comparison.

**Method comparison.** `backend/method_comparison.py` runs the generator's model 200 times per scenario and scores the v1.0 method (one pooled base per route, sold-out and outlier quotes kept, rounding before aggregation) and the current method on the same data against the true AIRIX (`backend/method_comparison.json`):

| Scenario | MAE, v1.0 → current | RMSE | Bias | Day-to-day noise | Flagged quotes per run |
|---|---|---|---|---|---|
| Base | 0.41 → 0.23 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.35 | 102 |
| Sold-out probability doubled | 0.41 → 0.24 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.36 | 101 |
| Quote noise doubled | 0.55 → 0.44 | 0.68 → 0.54 | −0.01 → 0.00 | 0.91 → 0.71 | 102 |
| 20 % of T+1 and T+7 quotes missing | 0.61 → 0.25 | 0.77 → 0.31 | −0.05 → 0.00 | 1.01 → 0.38 | 101 |

All figures except the flag counts are in index points. Day-to-day noise is the root mean square error of the day-on-day change.

**Schedule.** `backend/pipeline.py` runs the seven pipeline stages once; `backend/scheduler.py` runs it once a day at 02:00. Each run is stored as a dated snapshot. The last stage writes the API responses and downloads to `frontend/public/snapshot/`, which the dashboard uses when the live API is unavailable.
