# Tarjim — Architecture

_Draft v0.1 · 2026-12-02 · stack = Option 2 (local-first Python core + fronts; Tauri later)_

## 1. Component overview

```mermaid
flowchart TD
  subgraph Fronts
    CLI["CLI — Typer"]
    TUI["TUI — Textual"]
    WEB["Web UI — static (SvelteKit/Next) on 127.0.0.1"]
  end
  subgraph Core["tarjim core (Python)"]
    API["Local API — FastAPI (token + Origin check)"]
    ENG["Engine orchestrator"]
    SEC["Security: sanitizers · arg-guard · SSRF guard · realpath-root"]
    SCH["Scheduler — concurrency/speed limits, windows"]
    STORE[("SQLite WAL — jobs, history, presets\nOS app-data dir")]
  end
  subgraph Engines
    YT["yt-dlp (lib/pinned subprocess)"]
    HTTP["direct HTTP(S) + Range"]
    HLS["HLS/DASH via ffmpeg"]
    GDL["gallery-dl (optional)"]
    TOR["torrent — aria2c (optional)"]
    WH["whisperx (local STT + diarization, optional)"]
  end
  SYNC["Optional sync server — Laravel 13 + Filament 5\nE2E-encrypted (libsodium); no media stored"]

  CLI --> ENG
  TUI --> ENG
  WEB --> API --> ENG
  ENG --> SEC
  ENG --> SCH
  ENG --> STORE
  ENG --> YT & HTTP & HLS & GDL & TOR & WH
  Core -. opt-in, settings/history only .-> SYNC
```

## 2. Job state machine

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> probing
  probing --> ready
  ready --> downloading
  downloading --> paused
  paused --> downloading
  downloading --> postprocessing
  postprocessing --> completed
  downloading --> failed
  probing --> failed
  postprocessing --> failed
  failed --> queued: retry (backoff+jitter)
  queued --> canceled
  downloading --> canceled
  paused --> canceled
  completed --> [*]
```

Resume survives restart/crash via `.part` files + HTTP Range + yt-dlp `--continue`; the state is persisted in SQLite so an interrupted run is recoverable (`tarjim resume`).

## 3. Data model (SQLite, WAL)

- **jobs**: `id` · `url` · `kind` (video/playlist/course/batch) · `state` · `format_sel` · `progress` · `speed` · `eta` · `out_dir` · `files_json` · `engine` · `engine_cmd_redacted` · `error` · `created_at` · `updated_at`.
- **history**: completed jobs (metadata only; no media) for search/skip-downloaded.
- **archive**: downloaded IDs (skip already-downloaded).
- **presets** / **profiles**: saved option sets.
- **settings**: key/value (theme, locale, proxy, concurrency, download roots).

## 4. Module layout (target)

```
tarjim/
  core/        job model, state machine, orchestrator (job lifecycle), subtitle_steps
               (generate / prepare / mux / burn subtitles), scheduler
  engines/     ytdlp.py, http.py, gallerydl.py, torrent.py (aria2c) — hardened subprocess adapters
  security/    sanitize.py (filename/URL), argguard.py (-- + reject leading -), ssrf.py, paths.py (realpath-root)
  store/       sqlite.py (WAL), migrations
  api/         fastapi app (token, Origin/Host check, CSP, SSE progress)
  cli/         typer app (get/list/pause/resume/cancel/rm/formats/config/doctor, --json)
  tui/         textual app (queue, progress, RTL-aware)
  i18n/        ICU catalogs (en + 6), plural-aware
web/           static front end (built, served by api/)
server/        optional Laravel 13 + Filament 5 sync (separate deploy)
```

## 5. Security architecture (maps to audit findings)

| Control | Where | Audit link |
|---|---|---|
| Argument arrays only, **`--` before URL**, reject URLs starting with `-`, scheme allowlist | `security/argguard.py`, all engine adapters | **H1** |
| Web token + `Origin`/`Host` check + strict CSP + password for non-local bind | `api/` | **M1** |
| Full filename sanitizer (reserved names, trailing dots, bidi U+202E, NFC) + realpath-inside-root for write/delete | `security/sanitize.py`, `security/paths.py` | **M2** |
| SSRF guard (block private/loopback/link-local/metadata after DNS + on redirects) in server mode | `security/ssrf.py` | **F1** |
| Non-root container `USER` + HEALTHCHECK; CI actions pinned by SHA | `Dockerfile`, `.github/` | **H2/L1/L2** |
| External engines (yt-dlp/aria2c/gallery-dl/ffmpeg) resolved from `PATH` and run as hardened argument arrays (no shell); presence checked by `tarjim doctor`. *SHA-pinned binaries: planned, not yet implemented.* | `engines/` | supply chain |

## 6. Networking

System-proxy detection (env + OS); manual HTTP/HTTPS/SOCKS5 with keychain-stored creds; per-job proxy override; optional DoH. Works with a VPN, a proxy, or neither. Timeouts, retries w/ backoff+jitter, resume-on-flap, connectivity auto-resume. Per-job engine command + redacted log kept for view/retry.

## 7. First build slice (proposed)

The security core is the foundation and closes the top audit findings, so it goes first:
1. `security/sanitize.py` + `security/argguard.py` + `security/paths.py` — with **property-based/fuzz tests** (100% coverage target on these).
2. `core/` job model + state machine (unit-tested).
3. `store/sqlite.py` (WAL) persistence + resume.
4. `engines/ytdlp.py` + `engines/http.py` adapters (hardened exec).
Then the CLI (Typer) wraps the core, and TUI/Web follow.
