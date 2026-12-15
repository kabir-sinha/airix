# Methodology

AIRIX follows the two-level structure of a consumer price index: elementary indices per route, then a weighted aggregate.

## 1. Basket

Ten domestic city pairs: DEL-BOM, DEL-BLR, BOM-BLR, DEL-CCU, DEL-HYD, BOM-HYD, BLR-HYD, DEL-MAA, BOM-MAA and CCU-BLR. Each day, fares are recorded for 3 airlines at 5 booking horizons (T+45, T+30, T+15, T+7, T+1) on every route.

## 2. Quality checks

`backend/clean_data.py` assigns every observation a status and a reason.

| Check | Rule | Status |
|---|---|---|
| Missing fare | Total fare absent | Excluded |
| Duplicate | Same day, route, airline, flight and horizon | Excluded |
| Sold out | Availability marked sold out | Flagged |
| Outlier | More than 2.5 standard deviations from the route mean | Flagged |

Excluded observations leave the index. Flagged observations stay in the index and keep their reason, because a sold-out or unusual fare is still a quoted price. In the demonstration dataset, 4,997 of 5,250 observations are valid and 253 are flagged as sold out.

## 3. Elementary index (Jevons)

The base period is 1–7 July 2026 (days 1–7). For route *r*, the base price *bᵣ* is the geometric mean of every fare observed on that route in the base period. On day *t*, each observed fare *p* is divided by *bᵣ*, and the route index is the geometric mean of these price relatives, scaled to 100:

I(r,t) = 100 × ( ∏ pᵢ / bᵣ )^(1/n)

Geometric means at both steps keep the index consistent: across the base period, each route index has a geometric mean of 100.

`backend/index_math.py` (`jevons_index`, `geometric_base_price`). MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).

## 4. Weights

`backend/calculate_dgca_weights.py` sums DGCA passenger traffic in both directions for each city pair over January–May 2026, the latest period in the dataset, and divides by the basket total. DEL-BOM carries 21.1 % and DEL-BLR 15.0 %.

## 5. Aggregate index and contributions

AIRIX(t) = Σ wᵣ × I(r,t)

The contribution of route *r* to a daily movement is wᵣ × (I(r,t) − I(r,t−1)), in index points. Contributions sum to the change in AIRIX, within rounding: on the latest day the change is −1.2 points.

## 6. Frequencies

Weekly and monthly values are the geometric mean of the daily AIRIX values in each period (`backend/aggregate_frequency.py`).

## 7. Back-test

`backend/backtest_index.py` compares the daily AIRIX with a reference series over 35 days, both expressed on the same base period. With the demonstration dataset, the reference is the ground-truth index used to generate the fares. Results: MAE 0.92 points, RMSE 1.09 points, MAPE 0.91 %, mean error −0.08 points. A DGCA average-fare file can be passed with `--reference`; it is rebased to the same period before comparison.

## 8. Schedule

`backend/scheduler.py` runs the six pipeline stages once a day at 02:00 and stores each run as a dated snapshot.
