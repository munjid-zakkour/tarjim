# Third-party software in the Tarjim desktop installers

Tarjim itself is Apache-2.0 (see LICENSE). The installers also ship these separate
programs, unmodified, which Tarjim runs as external tools:

| Program | License | Source |
|---|---|---|
| FFmpeg / FFprobe (static build with libass, libx264) | GPL-3.0-or-later | https://ffmpeg.org — macOS builds: https://ffmpeg.martin-riedl.de ; Windows/Linux builds: https://github.com/BtbN/FFmpeg-Builds (build scripts and exact sources are published there) |
| yt-dlp | Unlicense | https://github.com/yt-dlp/yt-dlp |
| Amiri font | SIL Open Font License 1.1 | https://github.com/aliftype/amiri (see tarjim/assets/fonts/OFL.txt) |
| Python and its libraries (FastAPI, Starlette, Uvicorn, Pydantic, Typer, Click, …) | PSF / MIT / BSD | https://pypi.org |

Tools installed on the system (in `PATH`) are preferred over the bundled ones; the
bundled yt-dlp is copied to the user data folder and kept up to date with `yt-dlp -U`
(turn off with `tarjim config ytdlp_autoupdate off`).
