# AIRIX — Airfare Intelligence and Price Index Engine

Live demonstration: https://kabir-sinha.github.io/airix/

A statistical price index for Indian domestic airfares, built for Smart India Hackathon 2026 (SIH26056, Ministry of Statistics and Programme Implementation).

[![CI](https://github.com/kabir-sinha/airix/actions/workflows/ci.yml/badge.svg)](https://github.com/kabir-sinha/airix/actions/workflows/ci.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB)
![Next.js 16](https://img.shields.io/badge/Next.js-16-000000)

![AIRIX overview: headline index, trend, route contributions and weekly heatmap](docs/screenshots/airix_overview.webp)

*Overview dashboard.*

## Key results

Demonstration dataset: 62 collection days, 1 July to 31 August 2026; base 1–7 July 2026 = 100.

| Measure | Value | Source |
|---|---|---|
| AIRIX-21, headline (T+21 quotes), 31 August 2026 | 106.7, +0.5 points on the day | `backend/airix_summary.txt` |
| AIRIX composite (all six horizons), 31 August 2026 | 105.7, 0.0 points on the day | `backend/airix_summary.txt` |
| Routes | 10 city pairs among six metro hubs, 19.77 % of traffic in the bundled DGCA file, weighted by passengers | `backend/config/basket.csv` |
| Quotes | 44,640: 22,320 in the panel and 22,320 from the collector, 720 matched items | `backend/fares_cleaned.csv` |
| Quality split | Valid 42,672 (95.6 %), imputed 1,839, flagged 129, excluded 0 | `backend/fares_cleaned.csv` |
| Index error against v1.0, 200 simulated runs | MAE 0.41 → 0.23 points; 0.61 → 0.25 with 20 % of T+1 and T+7 quotes missing | `backend/method_comparison.json` |
| Recovery test, AIRIX-21 headline, 62 days | MAE 0.43, RMSE 0.53, largest error 1.20, bias 0.21 points | `backend/recovery_test_summary.json` |
| Recovery test, AIRIX composite, 62 days | MAE 0.14, RMSE 0.20, largest error 0.57, bias −0.03 points | `backend/recovery_test_summary.json` |
| Revisions | Not revised as later data arrive, under a fixed method version and basket (base week provisional until 7 July) | `backend/test_golden.py` |
| Automated tests | 240 | `backend/test_*.py` |

## What it does

- **Collects** fares for 10 city pairs, 3 airlines with 2 flights each, at 6 booking horizons (T+45, T+30, T+21, T+15, T+7, T+1), and collects the same flights from a bundled booking site with a browser-based collector.
- **Cleans** every quote with a status and a reason: valid, imputed (missing, sold out), flagged (outlier) or excluded (duplicate). The outlier check uses only past and same-day data.
- **Indexes** each route with a matched-item Jevons index: each flight, horizon and channel is compared with its own base price, and missing quotes are imputed from matched items.
- **Publishes** AIRIX-21 (T+21 quotes) as the headline beside the all-horizon composite, daily, weekly and monthly, with a chained monthly short index. Classified as COICOP 2018 item 07.3.3.1.2.01 Airfare.
- **Weights** routes from one basket file, by default DGCA passenger traffic; any basket with the same columns replaces it in one command.
- **Explains** each daily movement as route contributions in index points.
- **Validates** the method with a recovery test, a 200-run method comparison and a formula sensitivity panel, and serves every result, with CSV and JSON downloads, through a FastAPI service.
- **Shows** the official CPI Airfare index (Base 2024 = 100, MoSPI) on the Method page, on its own: Rural, Urban and Combined for the latest five months.
- **Publishes** a static copy of the dashboard on GitHub Pages, built from the snapshot with no requests to other sites: https://kabir-sinha.github.io/airix/.

## How it works

```mermaid
flowchart LR
  A[Quote panel] --> C[Quality checks and audit trail]
  B[Collector: bundled booking site] --> C
  C --> D[Matched-item Jevons per route]
  E[Basket file: DGCA traffic by default] --> F
  D --> F[AIRIX-21 and AIRIX: Young aggregation]
  F --> G[(SQLite run snapshots)]
  G --> H[FastAPI and downloads]
  H --> I[Next.js dashboard]
```

The method, with formulas and file references, is in [docs/methodology.md](docs/methodology.md).

## Design decisions

| Decision | Reason |
|---|---|
| Matched-item Jevons per route | Each item is compared with its own base price, so a change in the mix of quotes does not move the index, and a doubling and a halving of a fare offset exactly. MoSPI compiles CPI elementary indices with the Jevons formula ([MoSPI FAQ on the CPI 2024 series](https://www.mospi.gov.in/uploads/documents/documents/1770891066052-Annexure_V.pdf)). |
| T+21 headline beside an all-horizon composite | The headline holds the advance-purchase window fixed; the composite keeps the whole lead-time range. |
| Outlier check on past and same-day data | A later quote never changes an earlier status, so published values are not revised as later data arrive, under a fixed method version and basket. |
| 7-day base period | One day's prices do not fix the level of the whole series. |
| DGCA traffic weights in one replaceable basket file | Movements follow where passengers fly, and another basket needs no code change. |
| Weekly and monthly values over complete periods, plus a chained short index | No partial period is published. |
| Every quote kept with a status and reason | Each exclusion is auditable on the Data quality page. |
| Collector limited to the bundled site | A source gate refuses every address outside `scraper/mock_site/` and `http://127.0.0.1`. |

## Quick start

<details>
<summary>Backend (Python 3.13)</summary>

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 pipeline.py                          # every stage, including export_snapshot.py
python3 pipeline.py --basket my_basket.csv   # install another basket (route, weight, source) and rebuild
python3 pipeline.py --source filed-tariffs FILE   # add fares filed as tariffs (see docs/methodology.md, section 10)
python3 export_snapshot.py                   # refresh the published snapshot on its own
uvicorn main:app
```

API documentation: <http://127.0.0.1:8000/docs>. Downloads: `/api/download/series` and `/api/download/routes`, with `freq` and `format` (csv or json). Tests: `pip install -r requirements-dev.txt && pytest`.
</details>

<details>
<summary>Collector (optional)</summary>

```bash
cd scraper
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 -m playwright install chromium
python3 collect_fare_lab.py --workers 10     # writes backend/fares_scraped.csv
```
</details>

<details>
<summary>Dashboard (Node.js 22 or later)</summary>

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000>. Without the API, the dashboard shows the published snapshot. The static GitHub Pages build and the browser tests are described in [frontend/README.md](frontend/README.md).
</details>

## Repository map

```
backend/                 pipeline, index maths, API, scheduler, filed-tariff adapter, tests, DGCA data, basket file
backend/data_official/   official CPI Airfare series, its fetch output and SOURCE.md
frontend/                Next.js dashboard and published snapshot
frontend/e2e/            browser tests of the static site
scraper/                 collector, source gate and the bundled booking site
docs/                    methodology, problem-statement mapping, privacy, screenshots
scripts/                 privacy guard (git hooks and CI), static-site CSP placement and check
.githooks/               pre-commit, commit-msg and pre-push hooks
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

Code and documentation: [Apache License 2.0](LICENSE). DGCA traffic data and the derived weights: Open Database License 1.0. Details in [NOTICE](NOTICE).

Official CPI Airfare series (CPI, Base 2024 = 100, All India, item 07.3.3.1.2.01; MoSPI via eSankhyiki), shown on the Method page: source and terms in [backend/data_official/SOURCE.md](backend/data_official/SOURCE.md).

Not affiliated with or endorsed by MoSPI, DGCA or any airline.
