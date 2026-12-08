# Tarjim — Threat Model (STRIDE)

_2026-12-02 · covers the local core, CLI/TUI and the local Web UI. The optional sync server has its own model (added when built)._

## Assets
- The user's machine and files (download roots).
- The user's cookies/credentials when they opt into authenticated downloads.
- The job history and settings (local SQLite).

## Trust boundaries
1. **Untrusted input → engine subprocess** (URLs, titles, user options).
2. **Browser → local Web API** (same machine, but any page the user visits can try to reach `127.0.0.1`).
3. **Engine binaries ↔ the network** (the sites being downloaded from).

## STRIDE

| Category | Threat | Mitigation |
|---|---|---|
| **S**poofing | A malicious web page poses as the user's browser session against the local API (DNS-rebinding). | Host/Origin must be loopback; per-session token required; token is per-run and not persisted. |
| **T**ampering | A crafted URL/title injects engine options (`--exec`) or escapes the download folder. | Argument arrays + `--` + reject leading `-`; filename sanitizer; realpath-inside-root for write/delete. |
| **R**epudiation | A job's real action is unclear after the fact. | Each job stores the engine command (secrets redacted) + state history in SQLite. |
| **I**nformation disclosure | Cookies/proxy creds leak into logs/history/telemetry. | Secrets redacted from stored commands; no telemetry by default; cookies scoped to the job; `cookies.txt` (if persisted) stored `0600`. |
| **D**enial of service | A huge file or hostile server stalls the app. | Timeouts; speed-time/connect-time limits in the HTTP engine; per-job cancellation. |
| **E**levation of privilege | The Web UI reachable from the LAN without auth. | Bind `127.0.0.1` by default; `--allow-lan` requires `--password`; container runs non-root. |

## Residual risks (tracked)
- **SSRF (F1):** only relevant once a server/proxy mode fetches arbitrary URLs on the user's behalf — private-range blocking is designed but not yet needed for the local tool.
- **Engine trust:** yt-dlp/ffmpeg are trusted third parties; we pin versions and verify downloaded binaries by SHA-256, but a compromised upstream remains a supply-chain risk.
- **Other programs on the same computer (accepted):** in local mode the page at `http://127.0.0.1:<port>/` carries the session token, and any program on this computer that can reach the loopback address can fetch that page and use the API: start downloads into the download folder, cancel or remove jobs, delete their files (inside the download roots only). Web pages can't: the Host/Origin checks stop DNS rebinding, and the browser won't let another site read the page. Accepted because a program already running as you can read Tarjim's database and your files directly; the token protects against the browser, not against local software. **Shared computers** (several accounts on one machine): other accounts can reach `127.0.0.1` too, so run `tarjim web --allow-lan` without `--host`: it stays on `127.0.0.1` but asks for a password before the page or the API answer (`tests/test_web_security.py::test_loopback_with_password_needs_sign_in`).
- **Browser cookie extraction limits:** Chrome 127+ App-Bound Encryption (Windows) can prevent cookie reads; documented, Firefox/`cookies.txt` recommended.
