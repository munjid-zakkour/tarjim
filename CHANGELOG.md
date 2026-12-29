# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project adheres to
[Semantic Versioning](https://semver.org/). Commits use
[Conventional Commits](https://www.conventionalcommits.org/).

## [Unreleased]

### Changed
- **Downloads:** videos downloaded before are now skipped by default, in the web UI and the CLI, through the shared download archive. The web option is now *Download again* (CLI: `--no-archive`; `tarjim config archive off` restores the old default for both). A skipped job completes with a short note instead of an empty card.
- **Burning:** a burned download now leaves one video: the burned copy takes the download's name (as .mp4) and the original is deleted once the burn has succeeded. Every subtitle file stays beside it, since the burned copy has no subtitle tracks. The editor no longer offers *Save & burn* for such a job, because it would burn the subtitles in a second time.
- **Web:** preset cards have icons; *Coursera* now reads *Courses (دورات)* (the preset value `coursera` is unchanged). The fine-tune options are regrouped (Subtitles / Burn-in / Output / Advanced) and duplicates merged: no separate Whisper checkbox (Auto Arabic already transcribes), *Audio only* sits in the Quality menu, burning is chosen only in the burn menu, and one preview box.

### Added
- **Subtitles:** `--ensure-arabic` / `--no-ensure-arabic` (default from `tarjim config ensure_arabic on|off`) guarantees an Arabic `.srt`: existing captions are translated offline (argos); with none, `whisper-cli -l auto` transcribes and non-Arabic speech is translated, keeping the original transcript. Missing tools degrade to a warning, never a failed job.
- **Web:** *Auto Arabic subtitles* checkbox (initial state follows the config default).
- **CLI:** `tarjim config KEY [VALUE]` to show/change defaults.
- **Fonts:** Cairo (variable font) and Tajawal (Regular) are bundled next to Amiri (SIL OFL, unmodified from github.com/google/fonts), so they burn with no system install. They appear in the web font menu, `tarjim fonts` and `doctor`. About 650 KB added to the package.
- **Web:** a language menu next to Quit: العربية, English, 中文（简体）, Español, Français, Türkçe, Deutsch. The page is rendered in the chosen language (`tarjim_lang` cookie; Arabic by default, right-to-left only for Arabic) from the shared i18n catalogs (`web.*` keys), and the script gets its strings as a JSON block. Labels are now in one language instead of Arabic · English pairs. The new translations are machine-written and need a native review.
- **Web:** a theme menu next to the logo: System, Light, Dark, or Custom (pick a background and an accent colour; the rest is derived, and a dark background gets the dark base). The choice is kept in a cookie and rendered by the server, so pages load in it without a flash and without an inline script.
- **Web:** a grouped font menu for burning: the installed Arabic fonts (popular Google Fonts plus those macOS and Windows ship), installed Latin fonts for the English line, and popular free Arabic fonts that are not installed yet (listed, greyed out). The live preview uses the chosen font. `tarjim fonts` and `doctor` detect the longer list too.
- **Web:** job cards show the video's title and thumbnail. yt-dlp reports the title during the download, and a copy of the thumbnail is kept in the app's data folder (`thumbs/`, never the output folder). That copy is served by the page itself, so the CSP stays `img-src 'self'`, and it is deleted with the card.

### Fixed
- **Subscriptions:** `tarjim subs check` no longer marks the new items as seen, so `subs check --download` afterwards downloads them.
- **Direct links:** a `.part` file that was already complete no longer fails every Retry with error 416.
- `tarjim history --stats` counts burned videos again.
- Removing a running download (API, or `tarjim rm`) no longer brings it back to the list as canceled.
- **Web API:** a malformed JSON body gets a 400 answer, not a 500.
- **Web:** the page opens only with the link that `tarjim web` prints and opens, or in a browser that used that link since the last start. Before, any program or account on the computer could load the page and take its access token from it.
- `SECURITY.md` described a lockfile and an `osv-scanner` step that did not exist. CI now runs `pip-audit` on every pull request and weekly, and the page says what is really checked.
- `tarjim preview` works again. It stopped at start with an `ImportError`.
- **Audio only** no longer deletes a video of the same name in the folder. On sites with a single format, yt-dlp took the audio from that file and then removed it.
- **Study preset** keeps both videos again: the original with its selectable track, and the burned copy (`.burned.mp4`). Every other burn still leaves one video.
- **Skipping** now needs the same request (same options) to have finished before, with its file still there. Retrying a canceled or interrupted burn, or asking for the audio or another quality of a video downloaded before, was skipped with nothing done. A skipped job lists the files it already has. Videos in an older `archive.txt` are still skipped; that file is read but no longer written.
- **Download again** (CLI: `--no-archive`) now really downloads again. yt-dlp kept the finished file, so a burned video got its subtitles burned in a second time. Burned files now carry a tag, so Tarjim never takes one for the original.
- **Direct links:** a connection that drops early is now a failed download that Retry resumes. The short file used to be saved as a completed one.
- **Burn:** a hardware-encoded burn no longer uses far more bits than the source. The bitrate is capped at 3× the source's (SSIM ≈ 0.994). A 0.4 Mbps 720p video burned to 460 MB before and about 136 MB now.
- Offline translation no longer aborts the process when argostranslate's spaCy auto-download calls `sys.exit()` (PEP 668 environments).

## [2.0.0] — 2026-12-03 (stable "Tarjim")

First stable release of the rebuilt tool. Builds on `2.0.0-rc.2` with the
following since the release candidate:

### Added
- **Engines:** torrent/magnet support via aria2c (auto-routed); `--gallery` (gallery-dl); `--aria2c` external downloader for yt-dlp.
- **Performance:** concurrent batch downloads (`batch -j N`, SQLite tuned for concurrent writers); yt-dlp defaults to 4 concurrent fragments for HLS/DASH.
- **Web:** Server-Sent Events (`/api/events`) replace polling; high-contrast mode (follows the OS `prefers-contrast`) and a keyboard focus ring.
- **Subtitles:** `tarjim bilingual A.srt B.srt -o out.srt` merges two tracks into one dual-language file; `tarjim transcribe` (whisperx) with optional speaker labels (`--diarize`).
- **Reliability:** PO-token / `--extractor-args` passthrough (bot-check resistance); scheduler with time windows.
- **History:** `tarjim list --search <text> --state <state>` filtering.
- **Safety:** `rm --files` sends to the system Trash by default (`--permanent` to hard-delete).

### Changed
- `doctor` reports aria2c and gallery-dl as optional engines.

### Security
- Release checksums (`SHA256SUMS`) are minisign-signed in CI and re-verified before publishing; `scripts/verify-release.sh` and SECURITY.md document verification.

### Fixed
- Release workflow: signing step `if:` now sees the key (job-level env), so a configured key actually signs.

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

