# Third-party software in the Tarjim desktop installers

Tarjim itself is Apache-2.0 (see LICENSE). The installers also ship these separate
programs, unmodified, which Tarjim runs as external tools:

| Program | License | Source |
|---|---|---|
| FFmpeg / FFprobe (static build with libass, libx264) | GPL-3.0-or-later | https://ffmpeg.org — macOS builds: https://ffmpeg.martin-riedl.de ; Windows/Linux builds: https://github.com/BtbN/FFmpeg-Builds (build scripts and exact sources are published there) |
| yt-dlp | Unlicense | https://github.com/yt-dlp/yt-dlp |
| Amiri font | SIL Open Font License 1.1 | https://github.com/aliftype/amiri (see tarjim/assets/fonts/OFL.txt) |
| Cairo font (variable, unmodified) | SIL Open Font License 1.1 | https://github.com/google/fonts/tree/d2528f6d1f43/ofl/cairo (see tarjim/assets/fonts/Cairo-OFL.txt) |
| Tajawal font (Regular) | SIL Open Font License 1.1 | https://github.com/google/fonts/tree/9b481f8b7bcb/ofl/tajawal (see tarjim/assets/fonts/Tajawal-OFL.txt) |
| Python and its libraries (FastAPI, Starlette, Uvicorn, Pydantic, Typer, Click, …) | PSF / MIT / BSD | https://pypi.org |

Tools installed on the system (in `PATH`) are preferred over the bundled ones; the
bundled yt-dlp is copied to the user data folder and kept up to date with `yt-dlp -U`
(turn off with `tarjim config ytdlp_autoupdate off`).
