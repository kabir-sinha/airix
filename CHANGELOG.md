# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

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
