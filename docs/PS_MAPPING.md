# SIH26056 problem statement: requirement mapping

Each row names the code that addresses a requirement and states what that code does.

| Requirement | Implementation |
|---|---|
| Fare collection from airline and travel-agency sites | `scraper/scrape_real_data.py`: a Playwright scraper that fills a search form, waits for the results and extracts fares. It runs against the bundled booking site in `scraper/mock_site/`, not live sites. Its output, `backend/fares_scraped.csv`, is not merged into the index: `clean_data.merge_scraped` exists and is tested but is not called, because the two sources are on different fare scales. |
| Basket of city pairs weighted by DGCA passenger traffic | `backend/calculate_dgca_weights.py` with `backend/dgca_data/city_traffic.csv` (January–May 2026, the latest period in the dataset); output `backend/route_weights.csv`. |
| Booking horizons T+1, T+7, T+15, T+30, T+45 | `HORIZONS` in `backend/generate_data.py` and `scraper/scrape_real_data.py`. |
| Collection safeguards | `scraper/scrape_real_data.py`: one fixed User-Agent naming the project, a randomised 1.0–2.5 s delay between searches and a fresh browser context per route. |
| Missing, duplicate, sold-out and outlier handling | `backend/clean_data.py`: `flag_missing_fares`, `flag_duplicates` (excluded), `flag_sold_out`, `flag_outliers` (flagged, retained). |
| Base fare, taxes, UDF and convenience fee | `backend/fare_breakdown.py` `split_total_fare`; stored per observation in `FareObservation` (`backend/database.py`). |
| Index methodology | Jevons index per route against a geometric base over 1–7 July 2026 (`backend/index_math.py` `jevons_index`, `geometric_base_price`), weighted by DGCA traffic (`weighted_airix`). |
| Daily, weekly and monthly frequency | `backend/aggregate_frequency.py` (geometric mean of daily values); `GET /api/index/history?freq=` and `GET /api/heatmap?freq=`. |
| Price trend visualisation | AIRIX trend chart with a frequency toggle, `frontend/src/app/page.js`. |
| Sector-wise heatmap | `GET /api/heatmap`; `Heatmap` in `frontend/src/app/page.js`. |
| Lead-time elasticity | `backend/index_math.py` `lead_time_elasticity`; `frontend/src/app/lead-time/page.js` and `frontend/src/app/routes/[route]/page.js`. |
| API for data users | FastAPI service, `backend/main.py`, read-only GET endpoints, documented at `/docs`. |
| Back-test over at least 30 days | `backend/backtest_index.py`: 35 days against the ground-truth index of the demonstration data (label `synthetic_proxy_pending_dgca`). A DGCA average-fare file can be passed with `--reference`; it is rebased to the same base period. |
| Scheduled daily run | `backend/scheduler.py`: APScheduler, daily at 02:00 local time. |
| Automated tests | `backend/test_*.py`, run with `pytest`. |
| Documentation | `README.md`, `docs/methodology.md`, this file. |
