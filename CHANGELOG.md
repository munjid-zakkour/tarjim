# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project adheres to
[Semantic Versioning](https://semver.org/). Commits use
[Conventional Commits](https://www.conventionalcommits.org/).

## [2.0.0-rc.2] — 2026-12-03 (rebuild as "Tarjim")

**Tarjim** (ترجِم) — a local-first core engine with CLI, TUI and a local Web UI.

### Added
- New `tarjim` package: security core (sanitizers, argument guard, path confinement), job state machine, SQLite (WAL) store with crash-resume, yt-dlp + direct-HTTP engines, orchestrator, and a Typer CLI (`get/list/rm/resume/doctor/web`).
- Local Web UI (FastAPI) on 127.0.0.1 with per-session token, Host/Origin checks, strict CSP, and the Ink & Gilt identity (RTL/bilingual).
- i18n with CLDR plurals (7 locales; Arabic's 6 forms). English + Arabic complete.
- Apache-2.0 license; packaging (`pyproject.toml`), hardened Dockerfile (non-root + HEALTHCHECK), and GitHub Actions CI (SHA-pinned).
- Brand system: design tokens, logo, and a full icon set.
- Docs: business, architecture, threat model, user guide, how-it-was-built, SWOT.

### Security
- Closed audit findings H1 (argument injection), M1 (web auth/CSRF/rebinding), M2 (filename sanitization), H2 (container root), L1 (unpinned Actions), L2 (no HEALTHCHECK). Fuzz-tested sanitizers and delete-scope logic.

