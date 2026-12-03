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

**Use it without installing** — run the Web UI straight from a cache; it opens in your browser:

```bash
uvx --from "tarjim[web]" tarjim web           # with uv
pipx run --spec "tarjim[web]" tarjim web      # with pipx
```

It opens at `http://127.0.0.1:<port>` (loopback only, access token in the URL). Add `--port 8765` for a fixed link.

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
tarjim list                              # your downloads
tarjim resume                            # resume interrupted jobs
tarjim web                               # open the local Web UI
tarjim doctor                            # check yt-dlp / ffmpeg
```

## Documentation

- [User guide](docs/USER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [How it was built](docs/HOW_IT_WAS_BUILT.md)
- [Strengths & weaknesses](docs/STRENGTHS_WEAKNESSES.md) · [Security](SECURITY.md) · [Threat model](docs/security/THREAT_MODEL.md)
- [Business](docs/BUSINESS.md) · [Contributing](CONTRIBUTING.md) · [Legal](LEGAL.md) · [Disclaimer](DISCLAIMER.md)

## Disclaimer

Tarjim is a general-purpose downloader. **You are responsible for how you use it** and for respecting the rights of content owners and the terms of the sites you use. Tarjim does **not** circumvent DRM or bypass paywalls/subscriptions. See [DISCLAIMER.md](DISCLAIMER.md).

## License

[Apache-2.0](LICENSE).
