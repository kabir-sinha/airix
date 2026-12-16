# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Collection design with fixed flights: each day the same 60 flights are quoted at 6 horizons (T+21 added), with the channel fixed per item.
- Price specification: lowest bookable one-way economy fare including taxes and mandatory charges; GST at 5 %, airport charges from `backend/config/airport_charges.csv` (demonstration values), convenience fee recorded separately; `fare_class` column.
- Imputation of missing, sold-out and flagged quotes as in the CPI 2024 Expert Group report, section 4.6.4.3, for at most 7 days in a row.
- Daily sold-out rate per route (`soldout_rate_daily.csv`, `GET /api/sold-out`); T+1 and T+21 premiums over T+45.
- `backend/method_comparison.py`: Monte Carlo comparison of the v1.0 and current methods, 200 runs per scenario.
- Published snapshot of the API responses in `frontend/public/snapshot/`, shown by the dashboard when the live API is unavailable.
- Dashboard header chip naming the demonstration dataset and base period.
- AIRIX-21, the headline index: T+21 quotes only, the CPI 2024 21-day advance-purchase window, beside the all-horizon composite (`airix_21` in `GET /api/summary` and `GET /api/index/history`; dashboard headline card).
- Monthly short index, chained month on month (CPI 2024 Expert Group report, section 4.6.1.1), beside the direct monthly values.
- `GET /api/metadata`: COICOP 2018 classification (07.3.3.1.2.01 Airfare), method and data version.
- Basket file `backend/config/basket.csv` (route, weight, optional source) with checks; `backend/pipeline.py --basket FILE` installs another basket and rebuilds.
- Downloads: `GET /api/download/series` and `GET /api/download/routes`, daily, weekly or monthly, CSV or JSON, with a data-version stamp (data as-of date, SHA-256 of `fares_cleaned.csv`, method version `1.1`), so rebuilds of the same data are byte-identical; written to the snapshot too.
- `backend/index_series.csv`: both indices by method, frequency and series.

### Changed
- Elementary index: matched-item Jevons with a base price per item, replacing one pooled base per route.
- Aggregation: Young aggregate with no rounding before aggregation; contributions sum exactly to the change.
- Quality checks: statuses Valid, Imputed, Flagged and Excluded; duplicates keyed on date, route, airline, flight, horizon and channel. Outliers use only past and same-day data: in the base week, each fare against the item's base-week fares; from the 8th day, a same-day price-change check against the route's matched items (robust z beyond 5, MAD floor 0.01). Published values are never revised; the base week is provisional until it completes.
- Weekly and monthly values from item relatives over complete periods only.
- Lead-time elasticity: slope of log fare on log days to departure.
- Weights: DGCA traffic for November 2025 to October 2026, summing to exactly 1.
- Back-test renamed recovery test, with data source `simulated_true_index`; `--reference` takes a monthly series.
- API: `latest_geomean_fare_t21` replaces `current_average_fare`; `lead_time_elasticity`, `premium_t1_pct`, `premium_t21_pct` and `sold_out_rate_pct` added; airport charges replace the UDF field.
- Dashboard: "Method Validation" replaces "Model Validation"; new lead-time subtitle; the lead-time page shows the T+21 premium and elasticity per route; the recovery-test chart has a fitted scale and labelled days.
- API: `basket_weight_pct` and `weight_source` replace `dgca_weight_pct`.
- Pipeline stages and the run loop move from `backend/scheduler.py` to `backend/pipeline.py`.

### Removed
- `backend/aggregate_frequency.py` (weekly and monthly values now come from item relatives).
- `clean_data.merge_scraped`, which no longer matched the collection design.

## [1.0.0] — 2026-12-15

### Added
- Daily fare pipeline: generation, quality checks with an audit trail, Jevons route indices, DGCA traffic weights and SQLite snapshots.
- FastAPI service: summary, history, routes, contributions, heatmap, data quality and back-test endpoints.
- Next.js dashboard: overview, route index, route detail, lead-time index, data quality and model validation pages.
- Back-test of the index against a reference series over 35 days.
- Playwright scraper and bundled booking site.
- Methodology, problem-statement mapping and privacy documentation.
- CI with backend tests, dashboard lint and build, gitleaks and a privacy check; Dependabot for pip, npm and GitHub Actions.

### Security
- Next.js 16.5.2, which includes the December 2026 security fixes; Python and npm dependencies audited clean.
- API restricted to GET requests from the local dashboard origin, with route validation.

[1.0.0]: https://github.com/kabir-sinha/airix/releases/tag/v1.0.0
