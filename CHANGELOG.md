# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Recovery test of the AIRIX-21 headline beside the composite's: MAE 0.43, RMSE 0.53, largest error 1.20 and bias 0.21 points (`GET /api/backtest`, Method page).
- Sensitivity rows with DGCA weights from July 2025 to June 2026 and without the collector channel.
- SHA-256 of the basket file in the data-version stamp: API metadata, downloads and Data page.
- Method page and methodology: "Basket and weights", with the basket's share of DGCA traffic (19.77 %), and "Limitations".
- Tests that guard the published headline figures.

### Changed
- Source lines name both sources: 22,320 quotes from the demonstration panel and 22,320 collected from the AIRIX Fare Lab test site.
- Overview Chart 2 says that it covers all booking windows.
- Revision statements read: not revised as later data arrive, under a fixed method version and basket.

### Fixed
- T+1 and T+21 premiums pair each quote with the T+45 quote of the same flight and channel and pool all pairs into one geometric mean. Before, one channel's quote was taken per flight, so a pair could mix channels and depend on the order of the rows. Index values are unchanged.

## [1.4.0] — 2026-12-17

### Added
- Official CPI Airfare index, All India (Base 2024 = 100, item 07.3.3.1.2.01) from MoSPI's eSankhyiki API, saved unchanged in `backend/data_official/` by `backend/fetch_cpi_official.py`, with its source in `SOURCE.md`.

### Changed
- The Method page's CPI table shows the official series alone: Rural, Urban and Combined index and the Combined change on the previous month for the latest five months. AIRIX's demonstration figures are no longer placed beside it.
- `GET /api/cpi-comparison` reads the official file format (year, month, sector, index, inflation) and uses sector Combined for the series.

### Fixed
- `GET /api/cpi-comparison` no longer returns error text (code scanning alert 4): a file that cannot be used gives a fixed reason code and message, and the detail is logged on the server only.

### Documentation
- Docs brought in line with the code and the live site: dashboard README rewritten (pages, static build, browser tests), repository map, privacy, security scope and test count.

## [1.3.0] — 2026-12-17

### Added
- Info boxes open after the pointer rests on the "i" button, or on a click; they stay open while the pointer is on them and close with Esc or a click elsewhere.

### Changed
- Official-statistics look: flat sections, a navy accent, numbered charts and tables with a Source line, and a headline table on the Overview.
- System fonts instead of bundled web fonts.
- Light theme by default; dark only when chosen.
- Route pages are titled with an en dash and the city names, e.g. DEL–BOM, Delhi – Mumbai.

## [1.2.0] — 2026-12-17

### Added
- Filed-tariff adapter (`backend/adapters/filed_tariffs.py`): checks fares filed in a documented schema, rejects bad rows with reasons and adds the rest as quotes; `python pipeline.py --source filed-tariffs FILE`.

### Changed
- Dashboard redesign: light and dark themes, self-hosted Geist fonts, plain-language labels with a Glossary, and pages Overview, Routes, Booking window, Data quality, Method, Data, Glossary, About and Privacy.
- The bundled booking site is now the AIRIX Fare Lab; the collector is `scraper/collect_fare_lab.py`.
- `GET /` lists the API; `GET /api/routes/details` returns every route's detail in one response.
- The database keeps the latest 3 pipeline runs, with indexes on `run_id`.

## [1.1.0] — 2026-12-17

### Added
- AIRIX-21, the headline index: T+21 quotes only, beside the all-horizon composite; classified as COICOP 2018 item 07.3.3.1.2.01 Airfare (`GET /api/metadata`).
- Monthly short index, chained month on month, beside the direct monthly values.
- Collector: fills the bundled booking site's search form for every route, horizon and collection day; its 22,320 quotes enter the index as channel `collector`. The site serves the generator's fare model. A source gate refuses every address outside `scraper/mock_site/` and `http://127.0.0.1`.
- Basket file `backend/config/basket.csv` (route, weight, optional source), checked on install and use; `python pipeline.py --basket FILE` installs another basket and rebuilds.
- Downloads: `GET /api/download/series` and `GET /api/download/routes`, daily, weekly or monthly, CSV or JSON, with a data-version stamp (data as-of date, SHA-256 of `fares_cleaned.csv`, method version `1.1`); also in the published snapshot.
- Sensitivity panel: latest AIRIX-21 and AIRIX under the Jevons, Dutot and Carli formulas and under equal weights, with the method comparison (`GET /api/sensitivity`).
- CPI comparison panel: the CPI 2024 Airfare item index from a file placed in `backend/data_official/` (`.csv` or `.xlsx`, up to 5 MB, `.xlsm` refused), shown beside AIRIX monthly values (`GET /api/cpi-comparison`).
- Fixed flights quoted daily at 6 horizons (T+21 added); price specification with GST at 5 %, airport charges and the convenience fee recorded separately.
- Imputation of missing, sold-out and flagged quotes from matched items, for at most 7 days in a row.
- Daily sold-out rate per route; T+1 and T+21 premiums over T+45.
- `backend/method_comparison.py`: v1.0 against the current method, 200 simulated runs per scenario.
- Published snapshot of every API response, shown by the dashboard when the API is unavailable.
- Tests for no revision (data cut at 31 July and 15 August) and for byte-identical rebuilds; 194 tests in all.

### Changed
- Elementary index: matched-item Jevons with a base price per item.
- Aggregation: Young (Modified Laspeyres), nothing rounded before aggregation; contributions sum exactly to the change.
- Quality checks: statuses Valid, Imputed, Flagged and Excluded. Outliers use only past and same-day data: base-week fares against the item's base week, then a same-day price-change check against the route's matched items (robust z beyond 5, MAD floor 0.01). Published values are never revised.
- Weekly and monthly values from item relatives over complete periods only.
- Weights: DGCA traffic for November 2025 to October 2026.
- Lead-time elasticity: slope of log fare on log days to departure.
- Recovery test against the simulated true index replaces the back-test.
- API: `latest_geomean_fare_t21`, `lead_time_elasticity`, `premium_t1_pct`, `premium_t21_pct`, `sold_out_rate_pct`, `basket_weight_pct` and `weight_source`; airport charges replace the UDF field.
- Pipeline stages move to `backend/pipeline.py`; `backend/scheduler.py` runs it daily.
- Dashboard: AIRIX-21 headline card, monthly values, downloads, sensitivity and CPI comparison panels; "Method Validation" page.

### Removed
- `backend/aggregate_frequency.py`.

### Security
- `defusedxml` added: workbooks are parsed safely.
- Dev-only `semver` advisory resolved.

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

[Unreleased]: https://github.com/kabir-sinha/airix/compare/v1.4.0...HEAD
[1.4.0]: https://github.com/kabir-sinha/airix/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/kabir-sinha/airix/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/kabir-sinha/airix/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/kabir-sinha/airix/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/kabir-sinha/airix/releases/tag/v1.0.0
