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
| AIRIX, latest day, 31 August 2026 (base 1–7 July 2026 = 100) | 105.6 | `backend/airix_summary.txt` |
| Change on the previous day | −0.1 points | `backend/airix_summary.txt` |
| Routes in the basket | 10 | `backend/route_weights.csv` |
| Items tracked daily (route × airline × flight × horizon × channel) | 360 | `backend/airix_summary.txt` |
| Fare quotes | 22,320 | `backend/fares_cleaned.csv` |
| Quotes by status | Valid 21,090 (94.5 %), imputed 1,144, flagged 86, excluded 0 | `backend/fares_cleaned.csv` |
| Index error against v1.0 (simulation, 200 runs) | MAE 0.41 → 0.23 points; with 20 % of T+1 and T+7 quotes missing, 0.61 → 0.24 | `backend/method_comparison.json` |
| Heaviest route weights (DGCA traffic, November 2025–October 2026) | DEL-BOM 21.0 %, DEL-BLR 15.1 % | `backend/route_weights.csv` |
| Automated tests | 83 | `backend/test_*.py` |

## What it does

- **Collects** fares for 10 city pairs, 3 airlines with 2 flights each and 6 booking horizons (T+45, T+30, T+21, T+15, T+7, T+1).
- **Cleans** every observation with a recorded status and reason: valid, flagged (sold out, outlier) or excluded (missing, duplicate).
- **Indexes** each route with the Jevons formula, the geometric mean of price relatives, against a 7-day base period. MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)).
- **Weights** routes by DGCA passenger traffic, so DEL-BOM moves the index more than a thin route.
- **Explains** each daily movement as route contributions in index points, and reports the index at daily, weekly and monthly frequency.
- **Validates** the index against a known reference series and serves every result through a documented FastAPI service.

## How it works

```mermaid
flowchart LR
  A[Fare observations] --> B[Quality checks and audit trail]
  B --> C[Jevons index per route]
  D[DGCA city-pair traffic] --> E[Route weights]
  C --> F[Weighted AIRIX]
  E --> F
  F --> G[(SQLite snapshots)]
  G --> H[FastAPI]
  H --> I[Next.js dashboard]
```

The full method, with formulas and file references, is in [docs/methodology.md](docs/methodology.md).

## Design decisions

| Decision | Reason |
|---|---|
| Jevons elementary index per route | A doubling and a halving of a fare offset exactly. MoSPI compiles elementary indices in CPI (base 2024 = 100) with the Jevons index (short index formula) ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)). |
| 7-day base period | A base averaged over a week, like a CPI base year, keeps one day's prices from fixing the level of the whole series. |
| DGCA passenger traffic as weights | Index movements follow where passengers actually fly. |
| Weekly and monthly values as geometric means of daily values | One averaging method at every frequency. |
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
python3 generate_data.py && python3 clean_data.py && python3 calculate_dgca_weights.py
python3 calculate_index.py && python3 backtest_index.py && python3 load_to_database.py
uvicorn main:app
```

API documentation: <http://127.0.0.1:8000/docs>. Tests: `pip install -r requirements-dev.txt && pytest`.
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
