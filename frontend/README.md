# AIRIX dashboard (frontend)

The Next.js dashboard for [AIRIX](../README.md). It reads the AIRIX FastAPI backend and falls back to the published snapshot (`public/snapshot/`) when the API is unavailable. The static build for GitHub Pages reads the snapshot only.

Live demonstration: https://kabir-sinha.github.io/airix/

## Run it

Start the backend first (see the [main README](../README.md#quick-start)), then:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000>. The dashboard reads the API at `NEXT_PUBLIC_API_URL`, default `http://127.0.0.1:8000`, fixed at build time.

## Pages

| Route | What it shows |
|---|---|
| `/` | Overview: headline table, trend, what moved the composite and the weekly route heatmap |
| `/routes` | Every route's index in one table |
| `/routes/[route]` | One route, e.g. `/routes/DEL-BOM`: fare by booking window, fare breakdown and what moved it |
| `/booking-window` | How fares change as departure approaches |
| `/data-quality` | Cleaning audit trail: what was imputed, flagged or excluded, and why |
| `/method` | Recovery test, sensitivity, method comparison, the official CPI Airfare table, basket and weights, and limitations |
| `/data` | Downloads, monthly values and the data-version stamp |
| `/glossary` | Terms used on the site |
| `/about` | Problem statement, team, licence and accessibility |
| `/privacy` | What the site does with your data |

`/lead-time` and `/validation` redirect to `/booking-window` and `/method`; the static site, which cannot redirect, shows a short "page moved" note with the link instead.

## Look and behaviour

- Light theme by default; dark only when chosen, remembered in one `localStorage` key (`airix-theme`).
- System fonts; nothing is downloaded from another site.
- Info boxes ("i") open when the pointer rests on them or on a click, and close with Esc or a click elsewhere.
- Numbered charts and tables, each with a Source line.

## Static site for GitHub Pages

`AIRIX_PAGES=1` builds a static export to `out/` under the base path `/airix`, reading only the snapshot. The Pages workflow (`.github/workflows/pages.yml`) runs:

```bash
cd frontend
AIRIX_PAGES=1 npx next build
cd ..
python3 scripts/place_csp_first.py frontend/out    # Content-Security-Policy first in every page
python3 scripts/check_static_site.py frontend/out  # allowed URLs only, no local paths or metadata
```

## Browser tests

`e2e/` holds Playwright checks of the static site: `pages.py` (every page, light and dark, 1440 and 390 px, no request to another site), `theme.py` and `infotip.py`. Serve `out/` under `/airix` (for example from a folder holding a link named `airix` to `frontend/out`, with `python3 -m http.server 8790`), then from the repository root:

```bash
PLAYWRIGHT_BROWSERS_PATH=scraper/.browsers scraper/.venv/bin/python frontend/e2e/pages.py http://127.0.0.1:8790/airix
```

They use the collector's Playwright install (see the main README).

## Stack

Next.js 16 (App Router), React 19, Tailwind CSS 4, Recharts. Shared layout and UI pieces are in `src/components/`, API and snapshot calls in `src/lib/api.js`, number formatting in `src/lib/format.js`, Source lines in `src/lib/sources.js`.

## Scripts

| Command | Does |
|---|---|
| `npm run dev` | Development server with hot reload |
| `npm run build` | Production build |
| `npm run start` | Serve the production build |
| `npm run lint` | ESLint |
