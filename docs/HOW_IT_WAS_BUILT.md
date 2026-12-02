# How Tarjim was built

This is the story of how **Tarjim** was built — the decisions, the tools, and how each piece works — so the next contributor (or the next you) can get the most out of it.

## The arc

1. **Audit first (read-only).** We proved what the tool actually was (an Arabic-first yt-dlp/ffmpeg wrapper with a CLI, a tiny web panel, and a Laravel integration), measured it, and ranked security findings — before changing a line.
2. **Business & name.** A short [business document](BUSINESS.md), then the name **Tarjim** (ترجِم, "translate") — chosen for meaning and because npm/PyPI/crates were all free.
3. **Identity.** A "quiet luxury" **Ink & Gilt** direction: a serif wordmark, a monogram that is a *T* with a subtitle bar and two dots echoing the Arabic ت, [design tokens](design/tokens.json), and a full icon set generated from source SVGs by `docs/design/icons/build-icons.sh`.
4. **Rebuild, security-first.** A new `tarjim/` package, starting with the trust boundary.

## Architecture in one breath

A small **core** (job model + state machine + SQLite WAL store) drives **engine adapters** (hardened yt-dlp subprocess; a stdlib HTTP downloader with Range resume) through an **orchestrator**, behind three fronts (CLI, Web, TUI-to-come) and an **i18n** catalog shared by all. Full diagrams in [ARCHITECTURE](ARCHITECTURE.md).

## How the key features work

- **Resume after a crash:** every state transition is persisted to SQLite; on `resume`, in-flight jobs re-enter the queue and the engines pick up from `.part` files (HTTP Range / yt-dlp `--continue`).
- **Argument-injection defense:** engines are invoked as *arrays*; `security/argguard.py` rejects URLs starting with `-`, allowlists schemes, and inserts `--` before every URL — so a hostile "URL" can never become a yt-dlp option like `--exec`.
- **Safe delete:** `security/paths.py` resolves real paths and refuses anything outside the job's download root, so "delete files" can't escape the folder (symlinks included).
- **Arabic filenames:** `security/sanitize.py` keeps Arabic letters, NFC-normalizes, and strips bidi overrides (U+202E) and Windows-reserved names.
- **Web safety:** `api/server.py` binds localhost, checks a per-session token in constant time, verifies Host/Origin are loopback (DNS-rebinding), and ships a strict CSP with no inline scripts.
- **Arabic plurals:** `i18n/` implements the six CLDR Arabic forms (zero/one/two/few/many/other).

## Tools used along the way

- **Audit:** `tokei`, `gitleaks`, `semgrep` (OWASP), `trivy`, `osv-scanner`.
- **Build:** `hatchling`, `ruff`, `pytest`; `librsvg` + ImageMagick + `iconutil` for icons.
- The brief also referenced **Understand-Anything**, **REA** and **fast-anything** — we deliberately deferred them: the repo is small enough for ripgrep + targeted reads, it ships no built artifacts to reverse-engineer, and performance work (where `fast-anything` could help) comes after profiling.

## Power-user recipes

- `tarjim get "<URL>" --json | jq .files` — script around downloads.
- Keep a shell alias per profile; presets/profiles land as the CLI grows.
- Run `tarjim web --no-open` on a home server you reach over your own VPN (never `--allow-lan` without a password).

## Future & suggestions

TUI (Textual); SponsorBlock, live recording, RSS/channel subscriptions; PO-token anti-bot; bilingual subtitle merge + local Whisper with speaker labels; a built-in player and transcript search; a signed plugin system and a local MCP server so AI agents can queue downloads; Tauri native installers; and a Flutter mobile client over the sync API. Contributions welcome — start with an issue.
