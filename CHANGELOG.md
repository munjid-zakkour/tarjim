# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project adheres to
[Semantic Versioning](https://semver.org/). Commits use
[Conventional Commits](https://www.conventionalcommits.org/).

## [2.1.0] — 2026-12-31

### Upgrading from 2.0.0
- **Finished downloads are skipped.** A video is not downloaded again if the same request (same options) finished before and its file is still there. Use `--no-archive`, *Download again* in the web page, or `tarjim config archive off`. *Download again* replaces the existing file, and puts it back if the new download fails or is canceled.
- **The web page needs its link.** `tarjim web` opens it for you; with `--no-open`, open the printed link once in each browser after every start. In 2.0.0 any program or account on the computer could load the page and take its access token.
- **Auto-generated captions** are fetched by default when you ask for subtitles in specific languages (`--no-auto-subs` turns it off).
- **`tarjim subs check`** no longer marks items as seen. They stay listed until `subs check --download` has downloaded them.

### Added
- **Desktop apps** for macOS (Apple Silicon and Intel), Windows and Linux, with ffmpeg, yt-dlp and offline translation inside. They are not code-signed yet.
- **Burned-in subtitles** (`--burn`, `--mode soft|hard|both|auto`): correct Arabic shaping, two languages at once (`--dual`, `--dual-burn`), font, size, colour, outline and position, a file-size cap (`--max-size`), progress with ETA, and hardware encoding on macOS. After a burn only the burned video is kept, except with the Study preset, which also keeps the original with its selectable track. The subtitle files always stay.
- **Generated subtitles:** `--ensure-arabic` guarantees an Arabic `.srt`. It translates existing captions, or transcribes the video with Whisper first. `--gen-langs` does the same for other languages. Translation is offline (Argos), or by Claude when `ANTHROPIC_API_KEY` is set. Missing tools give a warning, never a failed download.
- **Transcription** uses whisper.cpp on the GPU when available, with whisperx as the fallback.
- **Subtitle tools:** choose where each language goes (in the video, burned, or an `.srt` file), attach your own file (`--sub-file`), shift, clean and normalize.
- **Web page:** redesigned, in seven languages, with light, dark and custom themes. It has ready-made presets, playlists, batches and courses, a queue you can pause and reorder, a subtitle editor, a live preview of the burn style, and each video's title and thumbnail.
- **Fonts:** Amiri, Cairo and Tajawal are bundled (SIL OFL), so Arabic burns with no system font.
- **Browser extension** for Chrome, Edge, Brave and Firefox: sends the page or a link to `tarjim web` (`tarjim extension`).
- **Laravel + Filament panel** in `integrations/laravel`.
- **Commands:** `playlist`, `course`, `watch` (clipboard), `formats`, `captions`, `preview`, `stylecard`, `fonts`, `history`, `profiles`, `config` and `selftest`. New `get` options include `--max-height`, `--name`, `--number` and `--dry-run`; `tarjim URL` is short for `tarjim get URL`.

### Changed
- Tarjim keeps the computer responsive: encodes run at low priority, and only one burn and one transcription run at a time.
- `doctor` also checks burning, Arabic fonts, translation and speech-to-text.
- The container saves to its `/downloads` volume by default.
- The new interface translations are machine-written and need a native review.

### Fixed
- **Direct links:** a dropped connection was saved as a finished, shorter file. It is now a failed download that Retry resumes. A `.part` file that was already complete no longer fails with error 416, and links without an extension get the file's real one.
- **Audio only** no longer deletes a video of the same name in the folder (sites with a single format).
- Jobs left by a closed or crashed run are recovered, and `tarjim rm` on a running job no longer brings it back.
- Canceling stops yt-dlp's and aria2c's own child processes too.
- A failed subtitle fetch no longer stops the video download, and a failed subscription download is tried again on the next check.
- `tarjim web`: Ctrl+C stops at once, also with a page open.
- `--allow-lan --password` now works from other devices.

### Security
- The page's access token is shown only to who has the link (see *Upgrading*). The LAN password can come from `TARJIM_WEB_PASSWORD` or a prompt, so it doesn't show in `ps`, and guesses are checked one at a time.
- Redirects of direct links go through the same URL checks as the link itself. Files reported by the download engines are accepted only inside the download folder.
- CI runs `pip-audit` on every pull request and weekly. `SECURITY.md` described a lockfile and an `osv-scanner` step that did not exist, and now lists what is really checked.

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

