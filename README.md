# AIRIX — Airfare Intelligence and Price Index Engine

A statistical price index for Indian domestic airfares, built for Smart India Hackathon 2026 (SIH26056, Ministry of Statistics and Programme Implementation).

[![CI](https://github.com/kabir-sinha/airix/actions/workflows/ci.yml/badge.svg)](https://github.com/kabir-sinha/airix/actions/workflows/ci.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB)
![Next.js 16](https://img.shields.io/badge/Next.js-16-000000)

![AIRIX overview: headline index, daily trend, route contributions and route network](docs/screenshots/airix_overview.webp)

*Overview dashboard, demonstration dataset.*

## Key results

| Measure | Value | Source |
|---|---|---|
| AIRIX-21, the headline (T+21 quotes, the CPI 2024 21-day advance-purchase window), 31 August 2026 (base 1–7 July 2026 = 100) | 106.8, −0.2 points on the previous day | `backend/airix_summary.txt` |
| AIRIX composite (all six horizons), same day | 105.7, −0.1 points on the previous day | `backend/airix_summary.txt` |
| Monthly short index, AIRIX-21 (chained, complete months) | July 101.09, August 104.44 | `backend/index_series.csv` |
| Routes in the basket | 10 | `backend/config/basket.csv` |
| Items tracked daily (route × airline × flight × horizon × channel) | 360 | `backend/airix_summary.txt` |
| Fare quotes | 22,320 | `backend/fares_cleaned.csv` |
| Quotes by status | Valid 21,083 (94.5 %), imputed 1,144, flagged 93, excluded 0 | `backend/fares_cleaned.csv` |
| Index error against v1.0 (simulation, 200 runs) | MAE 0.41 → 0.23 points; with 20 % of T+1 and T+7 quotes missing, 0.61 → 0.25 | `backend/method_comparison.json` |
| Heaviest route weights (DGCA traffic, November 2025–October 2026) | DEL-BOM 21.0 %, DEL-BLR 15.1 % | `backend/route_weights.csv` |
| Automated tests | 134 | `backend/test_*.py` |

## What it does

- **Collects** fares for 10 city pairs, 3 airlines with 2 flights each and 6 booking horizons (T+45, T+30, T+21, T+15, T+7, T+1).
- **Cleans** every observation with a recorded status and reason: valid, imputed (missing, sold out), flagged (outlier, imputed in the index) or excluded (duplicate). The outlier check uses only past and same-day data, so a published value is never revised.
- **Indexes** each route with a matched-item Jevons index: every flight, horizon and channel is compared with its own base price over a 7-day base period, and missing quotes are imputed from matched items (CPI 2024 Expert Group report, section 4.6.4.3). MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).
- **Publishes** AIRIX-21 (T+21 quotes) as the headline beside the all-horizon composite, classified as COICOP 2018 item 07.3.3.1.2.01 Airfare.
- **Weights** routes from one basket file, by default DGCA passenger traffic, so DEL-BOM moves the index more than a thin route. A basket given by the PSD replaces it in one command.
- **Explains** each daily movement as route contributions in index points, and reports daily, weekly and monthly values, with a chained monthly short index.
- **Validates** the method in a recovery test and a 200-run comparison, and serves every result, with CSV and JSON downloads, through a documented FastAPI service.

## How it works

```mermaid
flowchart LR
  A[Fare observations] --> B[Quality checks and audit trail]
  B --> C[Matched-item Jevons per route]
  D[DGCA traffic or PSD basket] --> E[Basket file]
  C --> F[AIRIX-21 and AIRIX, Young aggregation]
  E --> F
  F --> G[(SQLite snapshots)]
  G --> H[FastAPI]
  H --> I[Next.js dashboard]
```

The full method, with formulas and file references, is in [docs/methodology.md](docs/methodology.md).

## Design decisions

| Decision | Reason |
|---|---|
| Matched-item Jevons elementary index per route | Each item is compared with its own base price, so a change in the mix of quotes does not move the index, and a doubling and a halving of a fare offset exactly. MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)). |
| 7-day base period | A base averaged over a week, like a CPI base year, keeps one day's prices from fixing the level of the whole series. |
| T+21 headline beside the all-horizon composite | Matches the CPI 2024 21-day advance-purchase window for domestic air travel; the composite keeps the full lead-time picture. |
| DGCA passenger traffic as default weights, in one replaceable basket file | Index movements follow where passengers actually fly, and the PSD can supply its own basket. |
| Weekly and monthly values from each item's geometric-mean relative, plus a chained monthly short index | Complete periods only; the short index follows the CPI 2024 Expert Group report, section 4.6.1.1. |
| Every observation kept with a status and reason | Each exclusion is auditable on the Data Quality page. |
| Every pipeline run stored as a dated snapshot | Past results stay available after each run. |
| Scraper built against a bundled booking site | The collection method runs end to end without automated access to live airline or travel-agency pages. |

## Quick start

<details>
<summary>Backend (Python 3.13)</summary>

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 pipeline.py                         # every stage, with the basket in config/basket.csv
python3 pipeline.py --basket psd_basket.csv  # install another basket (route, weight, source) and rebuild
uvicorn main:app
```

API documentation: <http://127.0.0.1:8000/docs>. Downloads: `/api/download/series` and `/api/download/routes` with `freq` and `format` (csv or json). Tests: `pip install -r requirements-dev.txt && pytest`.
</details>

<details>
<summary>Dashboard (Node.js 22 or later)</summary>

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000> with the API running.
</details>

## Repository map

```
backend/    pipeline, index maths, API, scheduler, tests, DGCA data
frontend/   Next.js dashboard
scraper/    Playwright scraper and the bundled booking site it runs against
docs/       methodology, problem-statement mapping, privacy, screenshots
scripts/    privacy guard used by the git hooks and CI
.githooks/  pre-commit, commit-msg and pre-push hooks
```

## Privacy checks

The hooks in `.githooks/` run `scripts/privacy_guard.py` (and gitleaks, if installed) before every commit and push. Enable them once per clone:

```bash
git config core.hooksPath .githooks
```

## Team

Team AIRIX, Bennett University. Team lead: [Kabir Sinha](https://github.com/kabir-sinha).

## Security

Report vulnerabilities privately. See [SECURITY.md](SECURITY.md).

## Licence

Code and documentation: [Apache License 2.0](LICENSE). DGCA traffic data and the derived route weights: Open Database License 1.0. Details in [NOTICE](NOTICE).

Not affiliated with or endorsed by MoSPI, DGCA or any airline.
