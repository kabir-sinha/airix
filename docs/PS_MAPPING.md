# SIH26056 problem statement: requirement mapping

Each row names the code that addresses a requirement and states what that code does.

| Requirement | Implementation |
|---|---|
| Fare collection from airline and travel-agency sites | `scraper/scrape_real_data.py`: a Playwright scraper that fills a search form, waits for the results and extracts fares, split into components with `backend/fare_breakdown.py`. It runs against the bundled booking site in `scraper/mock_site/`, not live sites. |
| Basket of city pairs weighted by DGCA passenger traffic | `backend/calculate_dgca_weights.py` with `backend/dgca_data/city_traffic.csv` (November 2025 to October 2026, both directions); weights sum to exactly 1; output `backend/route_weights.csv`. |
| Booking horizons T+1, T+7, T+15, T+30, T+45 | `HORIZONS` in `backend/generate_data.py` and `scraper/scrape_real_data.py`: these five and T+21. On each collection day the same flights are quoted for departures that many days ahead. |
| Collection safeguards | `scraper/scrape_real_data.py`: one fixed User-Agent naming the project, a randomised 1.0–2.5 s delay between searches and a fresh browser context per route. |
| Missing, duplicate, sold-out and outlier handling | `backend/clean_data.py`: duplicates excluded (`flag_duplicates`); missing and sold-out quotes marked Imputed (`mark_missing`, `mark_sold_out`); outliers flagged by robust z per item (`flag_outliers`). The index imputes every quote that is not Valid (`backend/index_math.py`, `item_relatives`). |
| Base fare, taxes, UDF and convenience fee | `backend/fare_breakdown.py` `split_total_fare`: base fare, fuel surcharge, GST at 5 % and airport charges (UDF and aviation security fee, `backend/config/airport_charges.csv`); the convenience fee is recorded separately. Stored per quote in `FareObservation` (`backend/database.py`). |
| Index methodology | Matched-item Jevons per route against item base prices over 1–7 July 2026, with imputation as in the CPI 2024 Expert Group report, section 4.6.4.3 (`backend/index_math.py`); Young aggregation with the DGCA weights, section 4.6.2 (`weighted_airix`). |
| Daily, weekly and monthly frequency | `backend/calculate_index.py`: weekly and monthly values from the item relatives over complete periods only (`complete_periods`, `period_route_index`); `GET /api/index/history?freq=` and `GET /api/heatmap?freq=`. |
| Price trend visualisation | AIRIX trend chart with a frequency toggle, `frontend/src/app/page.js`. |
| Sector-wise heatmap | `GET /api/heatmap`; `Heatmap` in `frontend/src/app/page.js`. |
| Lead-time elasticity | `backend/index_math.py` `lead_time_elasticity` (slope of log fare on log days to departure) and `horizon_premium_pct` (T+1 and T+21 over T+45); `frontend/src/app/lead-time/page.js` and `frontend/src/app/routes/[route]/page.js`. |
| API for data users | FastAPI service, `backend/main.py`, read-only GET endpoints, documented at `/docs`, including the daily sold-out rate (`GET /api/sold-out`). |
| Back-test over at least 30 days | `backend/backtest_index.py`: a recovery test over 62 days against the simulated true index (data source `simulated_true_index`). A monthly reference, DGCA average fares or the CPI 2024 Airfare item index, can be passed with `--reference`. `backend/method_comparison.py` compares the v1.0 and current methods over 200 simulated runs per scenario. |
| Scheduled daily run | `backend/scheduler.py`: APScheduler, daily at 02:00 local time, seven stages. |
| Automated tests | `backend/test_*.py`, 83 tests, run with `pytest`. |
| Documentation | `README.md`, `docs/methodology.md`, this file. |
