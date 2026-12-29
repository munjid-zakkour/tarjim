<div align="center">

# Tarjim · ترجِم

**Download video with its subtitles — done right. Arabic-first, local-first, private.**

Built on `yt-dlp` + `ffmpeg`. CLI · TUI · local Web UI. macOS · Linux · Windows.

Apache-2.0 · no ads · no telemetry by default

English · [العربية](README.ar.md) · [简体中文](README.zh-Hans.md) · [Español](README.es.md) · [Français](README.fr.md) · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

</div>

---

> **Status:** `2.0.0` released — signed artifacts on [GitHub Releases](https://github.com/munjid-zakkour/tarjim/releases/tag/v2.0.0) (verify with [`minisign`](SECURITY.md#verifying-a-release)), on [PyPI](https://pypi.org/project/tarjim/), and as a container on [GHCR](https://github.com/munjid-zakkour/tarjim/pkgs/container/tarjim).

## Why

Downloading online video *with correct subtitles* — especially correct **Arabic** subtitles — is fiddly: the right yt-dlp flags, MP4 only accepting `mov_text`, SRT→ASS conversion, and the fact that ffmpeg's `subtitles` filter breaks Arabic letter-joining while only the `ass` filter with `shaping=complex` fixes it. Tarjim turns all of that into one tool, with a quiet, crafted interface and seven languages.

## Features (v2.0 target)

- **Sources:** 1000+ sites via yt-dlp, playlists/channels, direct HTTP, HLS/DASH.
- **Downloads:** format/quality picker, audio-only, pause/resume/cancel, **resume after restart**, batch, concurrent, speed limit, auto-retry, skip-already-downloaded.
- **Delete modes:** remove from history only, or history **and** files — files deleted only inside your download folder (realpath-checked).
- **Subtitles (Tarjim's heritage):** any language, embed or save separately, SRT/VTT/ASS, Arabic ASS shaping, dual subtitles, local Whisper (offline).
- **Access:** opt-in cookies from browser, `cookies.txt`, proxy / VPN friendly.
- **Interfaces:** CLI, TUI, and a local Web UI (127.0.0.1 only, token-protected).
- **7 languages:** English, العربية, 简体中文, Español, Français, Türkçe, Deutsch. Full RTL.
- **Privacy & safety:** no telemetry by default; hardened against command injection, SSRF and path traversal.

## Install

Needs `yt-dlp` and `ffmpeg` on your PATH (plus Python ≥ 3.11 for the pip/pipx methods).

```bash
pipx install tarjim                           # recommended
pip install "tarjim[web]"                     # includes the local Web UI
brew install munjid-zakkour/tarjim/tarjim     # macOS / Linux
```

**Use it without installing** — no `pip install`, no virtualenv to activate. `uvx`/`pipx run`
build and run Tarjim in a throwaway environment on the fly (Python ≥ 3.11, plus `yt-dlp`/`ffmpeg`):

```bash
uvx --from "tarjim[web]" tarjim web           # the local Web UI, opens in your browser
uvx --from tarjim tarjim get "URL" --burn     # or any CLI command
pipx run --spec "tarjim[web]" tarjim web      # same, with pipx
```

The Web UI opens at `http://127.0.0.1:<port>` (loopback only, access token in the URL). It uses port 8765 when free (the browser extension's default), otherwise any free port.

> Tarjim builds on `yt-dlp` + `ffmpeg` and the `typer`/`fastapi` stack, so — unlike a single stdlib
> script — it isn't one file you copy around; `uvx` is the equivalent: one command, nothing installed.

> **`uvx` runs the *published* version.** `uvx --from "tarjim[web]" …` and `pipx run` fetch the
> release from PyPI — they do **not** see uncommitted/unpublished changes in a local checkout.

### Run your local source from anywhere

Working on Tarjim and want the `tarjim` command, with your edits, available in every directory?
Install it once as an **editable** tool — it reads your working tree, so changes show up on the next run
(the served code reflects whichever git branch is checked out):

```bash
uv tool install --editable "/path/to/tarjim[web]"   # `tarjim` now on your PATH, from the source
tarjim web -o ~/Downloads                            # run it from any folder
```

`-o ~/Downloads` sets where files are saved (otherwise they land in the current directory). Update it
later with `uv tool upgrade tarjim`, or remove it with `uv tool uninstall tarjim`.

### Uninstall

```bash
pipx uninstall tarjim                                        # installed with pipx
pip uninstall tarjim                                         # installed with pip
brew uninstall tarjim && brew untap munjid-zakkour/tarjim    # installed with Homebrew
```

To also remove saved history and settings:

```bash
rm -rf "$HOME/Library/Application Support/tarjim"   # macOS
rm -rf "$HOME/.local/share/tarjim"                  # Linux
# Windows: delete %APPDATA%\tarjim
```

## Quick start

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim get "URL" --audio                 # audio only
tarjim get "URL" --burn                  # burn Arabic subtitles in (correct ass shaping)
tarjim get "URL" --dual-burn ar+en       # burn two languages (Arabic bottom, English top)
tarjim get "URL" --ensure-arabic         # no Arabic subtitles? translate captions, else Whisper + translate
tarjim get "URL" --gen-langs fr,tr       # ...and also French + Turkish (Claude if ANTHROPIC_API_KEY, else Argos)
tarjim config ensure_arabic on           # ...make that the default (--no-ensure-arabic skips it once)
tarjim playlist "URL" --limit 10         # download a whole playlist/channel (first 10)
tarjim get "URL" --dry-run               # print the download command without running it
tarjim list                              # your downloads
tarjim resume                            # resume interrupted jobs
tarjim web                               # open the local Web UI
tarjim doctor                            # check yt-dlp / ffmpeg
```

### Coming from vidsub

Every vidsub command and flag works in Tarjim (`tarjim URL` is short for `tarjim get URL`) — and `vidsub_web`'s controls are in `tarjim web`: job type (video / playlist / batch / course JSON), numbering, preset, Whisper fallback, merged dual tracks, CRF, max size, clip, subtitle offset, SponsorBlock, clean subtitles, hardware encode, skip-downloaded archive, file name, font, outline colour, shadow, top-line size and a server-rendered style card (the real libass burn). Web course manifests accept only video and `http(s)` subtitle URLs; per-lecture options and output folders stay CLI-only:

| vidsub | Tarjim |
|---|---|
| `-m soft\|hard\|both\|auto` | same (`auto`: soft track; no subtitles → Whisper + burn) |
| `--dual ar+en,ar+fr` | same — merged bilingual track(s), selectable; with `hard` the first pair is burned |
| `-l`, `-q`, `-j`, `-a`, `--hw`, `--direct`, `--clip`, `--crf`, `--max-size` | same |
| `--font --font-size --font-size-top --primary-colour --outline-colour --outline --shadow --margin-v` | same |
| `--auto-subs` / `--no-auto-subs` (make Arabic) | `--ensure-arabic` / `--no-ensure-arabic` (`--auto-subs`/`--no-auto-subs` here = YouTube auto-captions: on by default, as vidsub always fetched them, except when the languages are `all`) |
| `--profile`, `--preset` | `--preset` / `--profile` (built-ins incl. `coursera`; save your own with `--save-preset`) |
| `--no-archive` | `--archive/--no-archive` (default: `tarjim config archive`) |
| `--number --start-number --parallel` | on `playlist`, `batch`, `course` (which also take every `get` option) |
| `--keep` | always — SRT sidecars stay next to the video |
| `preview`, `stylecard`, `fonts`, `history --stats`, `profiles`, `selftest` | same commands |
| `subs URL` (subtitles only) | `tarjim preview` / the Web UI subtitle editor (`tarjim subs` = subscriptions) |
| config file defaults | `tarjim config` (`notify`, `archive`, `default_preset`, `ensure_arabic`) |

Burning re-encodes the whole video, so it shows its own %, speed and ETA. On macOS it
uses the hardware encoder (VideoToolbox, about 3x faster than x264, larger files) at a
bitrate sized to the video (about 2.4 Mbps at 480p, 8 at 1080p, 23 at 4K);
a CRF you set (`--crf N`, or the web CRF box) or `--hwaccel cpu` switches back to x264. Elsewhere it is x264 (`veryfast`)
unless you pass `--hw`.

### Generate subtitles (Arabic, then any language)

`--ensure-arabic` (or the *Auto Arabic subtitles* checkbox in the Web UI, which starts from the
`tarjim config ensure_arabic` default) guarantees a `NAME.ar.srt` next to each downloaded video;
`--gen-langs fr,tr` (Web UI: *Also generate*) does the same for any other languages. Both are
optional and off by default.

1. the language already exists → nothing to do;
2. captions in another language exist (English preferred) → translated, timing kept;
3. no captions → transcribed locally with `whisper-cli -l auto` (the original-language `.srt` is
   kept too), then translated.

**Translation is hybrid.** With `ANTHROPIC_API_KEY` set and `pip install "tarjim[ai]"`, Claude
translates in numbered batches with context (model `claude-opus-5-5`; override with
`TARJIM_CLAUDE_MODEL`; server-side fallbacks are enabled so a busy or refused request is retried
on a fallback model). Every batch must return every cue exactly once or it is retried in smaller
pieces; whatever still fails goes to offline **Argos** (`pip install "tarjim[translate]"`, models
installed on first use). Without a key, Argos does everything, fully offline. Set
`TARJIM_TRANSLATOR=argos` to never send text to the API. If a cue can't be translated, no file is
written (never half-translated) and the download still succeeds with a warning. Output uses Western
digits and, for Arabic, Arabic punctuation; `tarjim doctor` shows which engine is active. Machine
translation — review before publishing.

Speech-to-text (`--ensure-arabic`, `--gen-langs`, `--whisper`, `tarjim transcribe`) uses one path:
**whisper.cpp** (`brew install whisper-cpp`) with `~/models/ggml-large-v3.bin` — `--whisper-model`
takes a `.bin` path or a name such as `small` for `~/models/ggml-small.bin`. It runs on the GPU
when its build has one (Metal on Apple Silicon; CUDA/Vulkan builds elsewhere): on an M-series Mac
an 8 s clip took 9 s with ~1 s of CPU, against 56 s and 213 s of CPU on the CPU alone. whisperx is
the fallback when whisper.cpp is missing, and is still used for `transcribe --diarize`.
`tarjim doctor` shows which one is active.

## Desktop app (no Python needed)

Download from the release page: **macOS** `Tarjim-<version>-macos-arm64.dmg` (Apple Silicon) or
`…-macos-x86_64.dmg` (Intel), **Windows** `Tarjim-<version>-windows-x64-setup.exe`, **Linux**
`Tarjim-<version>-linux-x86_64.tar.gz`. They include ffmpeg (with libass for Arabic burning),
yt-dlp and the offline **Argos** translator, so there is nothing else to install.

- Double-click **Tarjim**: the web UI opens in your browser and saves to `~/Downloads/Tarjim`.
  Double-clicking again while it runs just reopens the page. Stop it with **Quit** in the page.
- Tools you installed yourself (newer ffmpeg/yt-dlp in `PATH`) are used first. The bundled
  yt-dlp updates itself once a day (`tarjim config ytdlp_autoupdate off` to disable).
- The CLI is inside too, for example `/Applications/Tarjim.app/Contents/MacOS/Tarjim get URL`.
  The terminal UI and Whisper models are not bundled; use `pip install tarjim` for the TUI.
- Translation works offline with no key: Argos downloads each language pair's model (~100 MB)
  the first time it is needed. With `ANTHROPIC_API_KEY` set, Claude is used instead.
- Builds are not code-signed yet. On macOS, right-click → **Open** the first time. On Windows,
  SmartScreen → **More info → Run anyway**.
- Build them yourself: `pip install ".[web]" pyinstaller && python packaging/build.py`
  (for offline translation, install Argos first as in `.github/workflows/installers.yml`).
  Third-party licenses are in [packaging/THIRD_PARTY.md](packaging/THIRD_PARTY.md).

## Browser extension

Send the page you're on (or any link, via right-click) to Tarjim without copying URLs.
Works in Chrome, Edge, Brave and Firefox:

```bash
tarjim extension -o ~/tarjim-extension   # copy it out of the package (+ --zip for Firefox)
tarjim web                               # listens on 127.0.0.1:8765 — the extension's default
```

Chrome/Edge/Brave: `chrome://extensions` → Developer mode → **Load unpacked** → the folder.
Firefox: `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on** → `manifest.json`.

The extension opens `http://127.0.0.1:8765/#add=<link>`, and the page only **fills in** the link.
You still press Download, because any website could link to that address. After each start, open the
link `tarjim web` printed once in that browser (it does this itself unless you pass `--no-open`). It needs just
`activeTab`, `contextMenus` and `storage`. It cannot read pages, has no host permissions, and only
talks to a loopback address. A red `!` badge means `tarjim web` isn't running. If port 8765 is
busy, set the printed address in the extension's settings.

## Laravel / Filament panel

[`integrations/laravel`](integrations/laravel/README.md) is a drop-in Laravel + Filament 4/5
panel (ported from vidsub's): add links in the browser, jobs run on the Laravel queue
through `tarjim get --json`, with a live status table. `TarjimService` also works on its
own from any PHP code.

## Documentation

- [المرجع الشامل — every command, option and UI control explained (Arabic)](docs/المرجع-الشامل.md) · as a PDF: `python docs/pdf/build.py` (needs Chrome + poppler)
- [User guide](docs/USER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [How it was built](docs/HOW_IT_WAS_BUILT.md)
- [Strengths & weaknesses](docs/STRENGTHS_WEAKNESSES.md) · [Security](SECURITY.md) · [Threat model](docs/security/THREAT_MODEL.md)
- [Business](docs/BUSINESS.md) · [Contributing](CONTRIBUTING.md) · [Legal](LEGAL.md) · [Disclaimer](DISCLAIMER.md)

## Disclaimer

Tarjim is a general-purpose downloader. **You are responsible for how you use it** and for respecting the rights of content owners and the terms of the sites you use. Tarjim does **not** circumvent DRM or bypass paywalls/subscriptions. See [DISCLAIMER.md](DISCLAIMER.md).

## License

[Apache-2.0](LICENSE).
