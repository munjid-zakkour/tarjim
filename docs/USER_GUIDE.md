# Tarjim — User Guide

> Commands below reflect the `tarjim` CLI, TUI, and Web UI as they stand.

## 1. Install & check

Requires Python ≥ 3.11 and `yt-dlp` + `ffmpeg` on your PATH.

```bash
pip install -e ".[web]"      # from a checkout (pipx install tarjim once published)
tarjim doctor                # verifies yt-dlp + ffmpeg (aria2c/gallery-dl optional)
```

## 2. The CLI

```bash
tarjim get "<URL>"                 # download a video (+ subtitles when available)
tarjim get "<URL>" -o ~/Movies     # choose the output folder
tarjim get "<URL>" -f "bestvideo+bestaudio"   # format selection
tarjim get "<URL>" --audio         # audio only
tarjim get "<URL>" -c firefox      # use cookies from your browser (opt-in)
tarjim get "<URL>" --proxy socks5://127.0.0.1:9050
tarjim get "<URL>" --gallery       # image gallery (gallery-dl)
tarjim get "magnet:?xt=urn:btih:…" # torrent/magnet (aria2c) — auto-routed
tarjim get "https://site/x.torrent"  # .torrent file (aria2c)
tarjim get "<URL>" --json          # machine-readable output

tarjim bilingual ar.srt en.srt -o dual.srt   # merge two subs into one dual-language .srt

tarjim list                        # all jobs, newest first
tarjim list -s youtube --state completed   # filter by text (URL/file) and/or state
tarjim resume                      # resume jobs interrupted by a crash/restart
tarjim rm <id>                     # remove a job from history
tarjim rm <id> --files             # …and delete its files (inside the job folder only)
```

Routing is automatic by URL: a direct media URL (e.g. a `.mp4`) uses the built-in HTTP downloader with **Range-based resume**; `magnet:`/`.torrent` go to the **torrent** engine (aria2c, no seeding after completion); `--gallery` forces **gallery-dl**; everything else goes through yt-dlp with `--continue`. Override with `--engine`. `aria2c` and `gallery-dl` are optional external dependencies.

## 3. The Web UI

```bash
tarjim web                 # opens http://127.0.0.1:<port>/?token=…
tarjim web --no-open       # don't open a browser automatically
```

- Bound to **127.0.0.1 only**, protected by a **per-session token** (in the URL).
- The page opens only with that link, or in a browser that used it since the last start. The token keeps
  out web pages and other accounts on this computer, not programs running as you. On a shared computer,
  `tarjim web --allow-lan` (no `--host`) also asks for a password; it stays on 127.0.0.1. See [the threat model](security/THREAT_MODEL.md).
- Paste a URL, press **Download** / Enter, watch progress, cancel in place.
- Exposing it to your LAN is possible but gated: `tarjim web --host 0.0.0.0 --allow-lan` asks for a
  password (or reads `TARJIM_WEB_PASSWORD`; `--password <pw>` works too but shows in `ps`).
  Other devices open `http://<this-computer's-IP>:<port>/` and sign in with the password.
  It is plain HTTP: anyone on the same network can read the traffic, so use it only on a network you trust.
  If the page doesn't open from another device: allow Python when macOS asks about incoming
  connections, and if a VPN is on (e.g. ProtonVPN), enable its **Allow LAN connections**. The VPN
  blocks local-network traffic otherwise. Tested with a phone on the same Wi-Fi.

## 4. Pause / resume / cancel & delete modes

- **Pause/resume/cancel** per job (and resume survives restarts via `.part` files + Range/`--continue`).
- **Delete** has two scopes: *history only* (`tarjim rm <id>`) or *history **and** files* (`--files`). File deletion is confined to the job's own download folder (resolved real path), so it can never remove anything outside it.

## 5. Cookies (opt-in, secure)

Tarjim never uses cookies unless you ask. When a site needs your login, pass `-c firefox|chrome|safari|edge|brave` or a `cookies.txt`. Cookies are scoped to the job, never written to logs/history/telemetry.

> **Chrome 127+ on Windows** uses App-Bound Encryption, so external tools often can't read its cookies, and Chrome locks its cookie DB while running. Prefer **Firefox** or an exported **cookies.txt**.

## 6. Proxy / VPN

Tarjim works with no proxy, a manual proxy (`--proxy http(s)://…` or `socks5://…`), your system proxy, or through a VPN. Network drops are retried with backoff and resumed.

## 7. Languages

Interface language follows your OS and can be switched; seven languages are supported (English, العربية, 简体中文, Español, Français, Türkçe, Deutsch) with full RTL for Arabic.

## 8. Troubleshooting

- **`yt-dlp`/`ffmpeg` not found** → `tarjim doctor`, then install them (`brew install yt-dlp ffmpeg`, or your package manager).
- **403 / bot check** → try `-c firefox` (your own login) or a proxy.
- **Arabic subtitles look broken** → ensure your ffmpeg has `libass` (`tarjim doctor` checks this).
- **A download won't resume** → check the `.part` file is still in the output folder; `tarjim resume`.
