# Privacy

AIRIX processes no personal data.

## What the software handles

| Data | Content | Personal data |
|---|---|---|
| Fare observations | Route, airline, flight code, dates, fare components | None |
| DGCA traffic | Monthly passenger totals between city pairs | None |
| SQLite snapshots | Index values, contributions, cleaned fares | None |
| Dashboard preferences | Light or dark theme, stored in the browser's `localStorage` | None |

## What the software does not do

- No accounts, sign-in, cookies or analytics.
- No calls to third-party services at run time. Fonts are bundled at build time.
- No access to live airline or travel-agency websites. The scraper runs against `scraper/mock_site/`.

## Repository safeguards

- Commits use GitHub-provided no-reply addresses.
- A pre-commit and pre-push privacy check blocks personal identifiers, local paths and non-UTC commit dates. Its denylist is local and not committed.
- CI runs gitleaks and the same privacy check on every push and pull request.
