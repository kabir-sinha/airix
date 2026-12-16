# Methodology

AIRIX follows the two-level structure of a consumer price index: elementary indices per route, then a weighted aggregate.

## 1. Basket

Ten domestic city pairs: DEL-BOM, DEL-BLR, BOM-BLR, DEL-CCU, DEL-HYD, BOM-HYD, BLR-HYD, DEL-MAA, BOM-MAA and CCU-BLR. Each day, fares are recorded for 3 airlines with 2 flights each at 6 booking horizons (T+45, T+30, T+21, T+15, T+7, T+1) on every route.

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
| Outlier | Robust z of the log fare above 3.5 in absolute value, per item over time | Flagged | Imputed (section 4) |
| None of the above | — | Valid | As quoted |

The robust z of a quote is (log fare − median) / (1.4826 × MAD), where the median and the median absolute deviation (MAD) are those of the item's own log fares over the collection period. Flagged quotes stay in the audit trail with their reason but do not enter the index.

In the demonstration data, 21,090 of 22,320 quotes are valid, 1,144 are imputed (695 sold out, 449 missing), 86 are flagged as outliers and none are duplicates.

## 4. Elementary index: matched-item Jevons

The base period is 1–7 July 2026. Each item *i* has its own base price *bᵢ*, the geometric mean of its valid quotes on the base days. An item needs at least 3 valid base days; otherwise it is left out of the index. On day *t*, the item relative is *Rᵢ(t)* = *pᵢ(t)* / *bᵢ*, and the route index is the geometric mean of the relatives of the route's items, times 100:

I(r,t) = 100 × ( ∏ Rᵢ(t) )^(1/n)

Because every item is compared only with its own base price, a change in the mix of quotes (for example a missing T+1 quote, which is far dearer than a T+45 quote) does not move the index.

**Imputation.** A quote that is missing, sold out or flagged is imputed as set out in the CPI 2024 Expert Group report, section 4.6.4.3: the item's previous relative times the geometric mean of the day-on-day change of the matched items observed on that route on both days,

Rᵢ(t) = Rᵢ(t−1) × ( ∏ⱼ pⱼ(t) / pⱼ(t−1) )^(1/m)

over the *m* items *j* of the route that are valid on days *t* − 1 and *t*. An item is imputed for at most 7 days in a row; after that it drops out of the index until it is observed again, when its relative is again taken against its base price.

In the demonstration data, all 360 items have a base price, 1,211 relatives are imputed, and 19 item-days have no relative because the 7-day limit was reached.

`backend/index_math.py` (`item_base_prices`, `item_relatives`, `route_index`); `backend/calculate_index.py`. MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).

## 5. Weights

`backend/calculate_dgca_weights.py` sums DGCA passenger traffic in both directions for each city pair over November 2025 to October 2026, and divides by the basket total. From January 2026 the source reports Mumbai and Navi Mumbai airports separately; both count towards Mumbai. The weights are rounded to 6 decimal places by the largest remainder, so they sum to exactly 1.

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

AIRIX is the Young aggregate of the route indices (CPI 2024 Expert Group report, section 4.6.2):

AIRIX(t) = Σ wᵣ × I(r,t), with Σ wᵣ = 1

Nothing is rounded before aggregation. The contribution of route *r* to a daily movement is wᵣ × (I(r,t) − I(r,t−1)), in index points; the contributions sum exactly to the change in AIRIX. On 31 August 2026 AIRIX is 105.6, a change of −0.1 points on the previous day.

**Weekly and monthly values.** For each item, the geometric mean of its daily relatives over the period; the route index is 100 times the geometric mean of these across the route's items; AIRIX is their Young aggregate. Only complete periods are published: weeks from Monday to Sunday and calendar months that lie wholly inside the collection period. The demonstration data give 8 weeks (6 July to 30 August) and 2 months: July 100.85 and August 103.99 (`backend/period_indices.csv`).

## 7. Lead-time measures and sold-out rate

On the latest collection day, for each route (`backend/calculate_index.py`, `lead_time_measures`):

- **Lead-time elasticity:** the least-squares slope of log fare on log days to departure, over the route's valid quotes. −0.18 means a 1 % shorter lead time goes with a fare about 0.18 % higher. Across routes it runs from −0.191 (DEL-CCU) to −0.154 (BOM-HYD).
- **Premiums over T+45:** for the same flights, the geometric mean of the ratio of the T+1 (or T+21) fare to the T+45 fare, minus 1, in %. The T+1 premium runs from 82 % to 110 % and the T+21 premium from 10 % to 22 %.
- **T+21 fare:** the geometric mean of the route's valid T+21 quotes.

The daily sold-out rate of each route is the share of its recorded quotes that were sold out (`backend/soldout_rate_daily.csv`, `GET /api/sold-out`); it averages 3.2 % in the demonstration data.

## 8. Validation and schedule

**Recovery test.** `backend/backtest_index.py` compares the daily AIRIX with the simulated true index of the demonstration data (data source `simulated_true_index`): each route's common price movement, base 1–7 July 2026 = 100, weighted like AIRIX. Over 62 days: MAE 0.22 points, RMSE 0.26 points, bias +0.02 points. A monthly external series can be passed with `--reference` and `--label`: DGCA monthly average-fare data, as named in SIH26056, or the CPI 2024 Airfare item index (07.3.3.1.2.01). Its schema is one row per month and series, with columns `month` (YYYY-MM) or `date`, `route` (a basket route or `All-India`) and `value` (a fare or an index). Both series are rebased to their first common month before comparison.

**Method comparison.** `backend/method_comparison.py` runs the generator's model 200 times per scenario and scores the v1.0 method (one pooled base per route, sold-out and outlier quotes kept, rounding before aggregation) and the current method on the same data against the true AIRIX (`backend/method_comparison.json`):

| Scenario | MAE, v1.0 → current | RMSE | Bias | Day-to-day noise |
|---|---|---|---|---|
| Base | 0.41 → 0.23 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.35 |
| Sold-out probability doubled | 0.41 → 0.23 | 0.52 → 0.29 | −0.02 → −0.01 | 0.68 → 0.36 |
| Quote noise doubled | 0.55 → 0.43 | 0.68 → 0.54 | −0.01 → −0.02 | 0.91 → 0.70 |
| 20 % of T+1 and T+7 quotes missing | 0.61 → 0.24 | 0.77 → 0.30 | −0.05 → −0.01 | 1.01 → 0.37 |

All figures are in index points. Day-to-day noise is the root mean square error of the day-on-day change.

**Schedule.** `backend/scheduler.py` runs the seven pipeline stages once a day at 02:00 and stores each run as a dated snapshot. The last stage writes the API responses to `frontend/public/snapshot/`, which the dashboard shows when the live API is unavailable.
