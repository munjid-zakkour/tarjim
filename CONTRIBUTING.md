# Contributing to Tarjim

Thanks for helping improve Tarjim (ترجِم) — an Arabic-first video + subtitle downloader with a CLI, a TUI and a local Web UI, over a small, security-first core.

## Development setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[web,tui,dev]"     # typer, fastapi/uvicorn, textual, ruff, pytest
# runtime engines:
brew install yt-dlp ffmpeg          # macOS (use your package manager on Linux)
```

## Before opening a PR

Run both — they mirror CI:

```bash
ruff check tarjim tests
pytest -q tests/
```

## Guidelines

- **Security-critical code** (`tarjim/security/`, the web auth in `tarjim/api/`) must keep its invariants and fuzz-test coverage. Never build shell strings; engines are invoked as argument arrays with `--` before URLs.
- **i18n:** add every new key to **all** locale catalogs under `tarjim/i18n/locales/` — the parity test (`tests/test_i18n_parity.py`) enforces this. See [docs/TRANSLATING.md](docs/TRANSLATING.md).
- **Docs / CHANGELOG:** update them for user-facing changes.
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/).
- **Scope:** by design Tarjim does **not** add DRM circumvention, paywall/subscription bypass, or bundled/shared credentials. Please don't propose these.

## Project layout

```
tarjim/
  security/   sanitizers, argument guard, path confinement
  core/       job model, state machine, orchestrator, subscriptions
  store/      SQLite (WAL) persistence
  engines/    yt-dlp, HTTP, gallery-dl adapters
  api/        FastAPI local Web UI
  tui/        Textual terminal UI
  i18n/       ICU-style catalogs (7 locales)
  cli.py      Typer CLI
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md).
