# Third-Party Notices

Tarjim orchestrates and depends on the following third-party software. Each is the property of its respective authors and is used under its own license. This file is maintained alongside releases.

## Runtime engines (external tools, not bundled)
| Component | License | Role |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense | Primary extractor/downloader |
| [FFmpeg](https://ffmpeg.org/) | LGPL-2.1+ / GPL (build-dependent) | Muxing, transcoding, subtitle burning (`libass`) |
| [whisper.cpp](https://github.com/ggerganov/whisper.cpp) | MIT | Optional local speech-to-text |

> The FFmpeg build you install determines its effective license. If Tarjim ever ships an FFmpeg binary, the exact build and license will be documented with that release.

## Python dependencies
| Package | License | Used by |
|---|---|---|
| [Typer](https://typer.tiangolo.com/) | MIT | CLI |
| [FastAPI](https://fastapi.tiangolo.com/) | MIT | Web UI (extra `web`) |
| [Uvicorn](https://www.uvicorn.org/) | BSD-3-Clause | Web server (extra `web`) |
| [argostranslate](https://github.com/argosopentech/argos-translate) | MIT | Optional offline translation (extra `translate`) |

Development only: pytest (MIT), ruff (MIT), hatchling (MIT), httpx (BSD-3-Clause).

## Clean-room note
Feature parity with GPL-licensed downloaders (e.g. OmniGet, LibreGet) is implemented from public feature descriptions. **No GPL source code is copied into Tarjim.**
