"""Burn subtitles into a video with correct Arabic shaping (ported from vidsub).

ffmpeg's common ``-vf subtitles=file.srt`` forces *simple* shaping, so Arabic
renders with broken letter-joining and reversed direction. Only the ``ass``
filter with ``shaping=complex`` enables HarfBuzz (joining) and FriBidi
(direction) inside libass. ``force_style`` is a ``subtitles``-filter option and
therefore unavailable here, so we convert SRT -> ASS and rewrite the style block
*in the file itself* — which gives finer control than ``force_style``: font,
size, colours, outline, shadow and margins.

ASS colours are **BGR**, not RGB: ``&HAABBGGRR``. White is ``&H00FFFFFF``.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

# Amiri, Cairo and Tajawal (SIL OFL, from github.com/google/fonts, unmodified) ship inside
# the package so burning Arabic works even when no Arabic font is installed system-wide;
# libass is pointed at them via `fontsdir`.
BUNDLED_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
BUNDLED_FONT = "Amiri"                              # the default
BUNDLED_FONTS = (BUNDLED_FONT, "Cairo", "Tajawal")

# Default subtitle appearance. Override any key via the ``style`` argument.
DEFAULT_STYLE: dict = {
    "font": BUNDLED_FONT,     # bundled Arabic font (assets/fonts); always available
    "font_size": 28,
    "font_size_top": 20,      # smaller secondary line for dual burn
    "primary_colour": "&H00FFFFFF",
    "outline_colour": "&H00000000",
    "outline": 1.6,
    "shadow": 0.6,
    "margin_v": 24,
}

# Hardware H.264 encoders by acceleration backend (also used by the yt-dlp engine's recode).
HWENC = {
    "videotoolbox": "h264_videotoolbox",
    "nvenc": "h264_nvenc",
    "qsv": "h264_qsv",
    "vaapi": "h264_vaapi",
    "amf": "h264_amf",
}


# Popular Arabic-capable fonts worth looking for (burning needs one with Arabic glyphs):
# free Google Fonts first (what `tarjim fonts` recommends), then the ones macOS and
# Windows ship.
GOOGLE_ARABIC_FONTS = ("Amiri", "Cairo", "Tajawal", "Almarai", "IBM Plex Sans Arabic",
                       "Noto Naskh Arabic", "Noto Sans Arabic", "Noto Kufi Arabic", "Readex Pro",
                       "Scheherazade", "Lateef", "Changa", "El Messiri", "Reem Kufi",
                       "Markazi Text", "Harmattan", "Mada", "Vazirmatn", "Lalezar")
ARABIC_FONTS = GOOGLE_ARABIC_FONTS + (
    "Geeza Pro", "SF Arabic", "Al Nile", "Al Bayan", "Baghdad", "Damascus", "Diwan Kufi",
    "Diwan Thuluth", "Farah", "KufiStandardGK", "Mishafi", "Muna", "Nadeem", "Sana", "Waseem",
    "Traditional Arabic", "Simplified Arabic", "Sakkal Majalla", "Arabic Typesetting",
    "Segoe UI", "Tahoma")
# Latin fonts for the English line of a two-language burn.
LATIN_FONTS = ("Arial", "Helvetica", "Helvetica Neue", "Verdana", "Georgia", "Times New Roman",
               "Trebuchet MS", "Roboto", "Open Sans")
# Windows names some font files differently from the family.
_FILE_STEMS = {"Traditional Arabic": ("trado",), "Simplified Arabic": ("simpo",),
               "Sakkal Majalla": ("majalla",), "Arabic Typesetting": ("arabtype",),
               "Segoe UI": ("segoeui",), "Times New Roman": ("timesnewroman", "times"),
               "Trebuchet MS": ("trebuc",), "Verdana": ("verdana",)}

_NAMED_COLOURS = {"white": "FFFFFF", "black": "000000", "yellow": "FFFF00", "red": "FF0000",
                  "green": "00C853", "blue": "2979FF", "cyan": "00E5FF", "orange": "FF9100"}


def ass_colour(value: str) -> str:
    """'#RRGGBB' / 'RRGGBB' / a colour name / an '&H…' value → ASS BGR '&H00BBGGRR'.

    Falls back to the default primary colour on anything unparseable.
    """
    v = str(value).strip()
    if v.upper().startswith("&H"):
        return v
    hexv = _NAMED_COLOURS.get(v.lower(), v.lstrip("#"))
    if len(hexv) != 6 or any(c not in "0123456789abcdefABCDEF" for c in hexv):
        return DEFAULT_STYLE["primary_colour"]
    rr, gg, bb = hexv[0:2], hexv[2:4], hexv[4:6]
    return f"&H00{bb}{gg}{rr}".upper()


STYLE_RANGE = {"font_size": (8, 200), "margin_v": (0, 1000), "outline": (0.0, 20.0),
               "shadow": (0.0, 10.0), "font_size_top": (8, 200)}


def make_style(*, font=None, size=None, size_top=None, colour=None, outline_colour=None,
               outline=None, shadow=None, margin=None) -> dict:
    """Burn style dict from CLI flags or web controls: unset keys omitted, numbers clamped
    to STYLE_RANGE, unparseable numbers ignored."""
    style: dict = {}
    if font:
        style["font"] = str(font)
    if colour:
        style["primary_colour"] = ass_colour(colour)
    if outline_colour:
        style["outline_colour"] = ass_colour(outline_colour)
    for key, value, cast in (("font_size", size, int), ("font_size_top", size_top, int),
                             ("outline", outline, float), ("shadow", shadow, float),
                             ("margin_v", margin, int)):
        if value in (None, ""):
            continue
        try:
            lo, hi = STYLE_RANGE[key]
            style[key] = min(max(cast(value), lo), hi)
        except (TypeError, ValueError, OverflowError):
            pass
    return style


def pick_hwaccel(hw: bool = False, crf=None, hwaccel: str | None = None) -> str | None:
    """Burn encoder choice: an explicit backend wins; --hw means auto-detect; a typed CRF
    asks for x264's quality control (macOS burns otherwise default to hardware)."""
    return hwaccel or ("auto" if hw else None) or ("cpu" if crf is not None else None)


def has_libass() -> bool:
    """ffmpeg must expose the `ass` filter (libass) to burn with shaping=complex."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    except OSError:
        return False  # ffmpeg not installed
    return " ass " in (r.stdout or "")


def _font_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        return [home / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts")]
    if sys.platform.startswith("win"):
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    return [home / ".fonts", home / ".local/share/fonts",
            Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]


def _font_stems() -> set[str]:
    """Lower-case, space-free stems of the font files on this system."""
    stems: set[str] = set()
    for d in _font_dirs():
        if not d.exists():
            continue
        try:
            stems.update(f.stem.lower().replace(" ", "") for f in d.rglob("*")
                         if f.suffix.lower() in (".ttf", ".otf", ".ttc"))
        except OSError:
            continue
    return stems


def fonts_installed(names, stems: set[str] | None = None) -> list[str]:
    """The ``names`` whose font file is on this system, in the order given. A file counts
    when its stem starts with the name (Cairo-Regular, GeezaPro), so "Sana" doesn't match
    NotoSansAnatolian."""
    stems = _font_stems() if stems is None else stems
    out = []
    for name in names:
        keys = _FILE_STEMS.get(name, ()) + (name.lower().replace(" ", ""),)
        if any(s.startswith(k) for s in stems for k in keys):
            out.append(name)
    return out


def arabic_fonts_installed() -> list[str]:
    """Names from ARABIC_FONTS whose font file is present on this system."""
    return fonts_installed(ARABIC_FONTS)


# Each x264/hw encode already uses every core; running several at once only thrashes
# CPU and RAM, so burns queue here while downloads keep going in parallel.
_ENCODE_SLOT = threading.BoundedSemaphore(1)


def niced(cmd: list[str]) -> tuple[list[str], dict]:
    """Run heavy work (encodes, transcription) below normal priority: the same speed on an
    idle machine, but the user's foreground apps stay responsive. (No preexec_fn: the web
    server runs jobs in threads.)"""
    if os.name == "nt":
        return cmd, {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    import shutil
    nice = shutil.which("nice")
    return ([nice, "-n", "10", *cmd] if nice else cmd), {}


class Canceled(RuntimeError):
    """The user canceled a long step (burn, transcription, translation)."""


def run_until(cmd: list[str], cancel=None, capture: bool = False, **kw):
    """``subprocess.run`` that a set ``cancel`` event stops within ~0.5 s (the process
    is terminated and Canceled raised). ``capture`` returns stdout/stderr as text."""
    pipe = subprocess.PIPE if capture else None
    with subprocess.Popen(cmd, stdout=pipe, stderr=pipe, text=capture, **kw) as p:
        while True:
            try:
                out, err = p.communicate(timeout=0.5)   # retrying loses no output
                return subprocess.CompletedProcess(cmd, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                if cancel is not None and cancel.is_set():
                    p.terminate()
                    p.communicate()
                    raise Canceled("canceled") from None


_TLS = threading.local()


def last_ffmpeg_error() -> str:
    """ffmpeg's last error line from this thread's latest failed run ('' if none)."""
    return getattr(_TLS, "err", "")


def call_ffmpeg(*args: str, on_progress=None, duration: float | None = None, cancel=None) -> int:
    """Run ffmpeg quietly. With ``on_progress`` and the input ``duration`` it reports
    ``on_progress(percent, speed, eta)`` about twice a second (ffmpeg ``-progress``);
    setting the ``cancel`` event stops it within ~0.5 s (returns -1). On failure its
    error line is kept for :func:`last_ffmpeg_error`."""
    _TLS.err = ""
    report = bool(on_progress and duration)
    # -progress also gives the loop a tick to notice ``cancel``
    pre = ["-progress", "pipe:1", "-nostats"] if report or cancel is not None else []
    cmd, kw = niced(["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", *pre, *args])
    try:
        # a file, not a pipe: an unread stderr pipe can fill up and stall ffmpeg
        with tempfile.TemporaryFile() as err:
            code = _run_ffmpeg(cmd, kw, err, pre, report, on_progress, duration, cancel)
            if code not in (0, -1):
                err.seek(0)
                lines = err.read()[-4000:].decode("utf-8", "replace").strip().splitlines()
                _TLS.err = lines[-1].strip() if lines else ""
            return code
    except OSError:
        _TLS.err = "ffmpeg is not installed"
        return 127  # -> treat as a failed run


def _run_ffmpeg(cmd, kw, err, pre, report, on_progress, duration, cancel) -> int:
    if not pre:
        return subprocess.run(cmd, stderr=err, **kw).returncode
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True, **kw) as p:
        done, speed = 0.0, ""
        for line in p.stdout:
            if cancel is not None and cancel.is_set():
                p.terminate()
                p.wait()
                return -1
            key, _, val = line.strip().partition("=")
            if key == "out_time_us" and val.lstrip("-").isdigit():
                done = max(int(val) / 1e6, 0.0)
            elif key == "speed":
                speed = val if val.endswith("x") else ""
            elif key == "progress" and report:
                on_progress(*_progress_values(done, duration, speed))
        return p.wait()


def _progress_values(done: float, total: float, speed: str) -> tuple[float, str, str]:
    """(percent, speed, eta 'm:ss' / 'h:mm:ss') from seconds encoded and ffmpeg's '2.1x'."""
    pct = min(done / total * 100, 99.9) if total else 0.0
    try:
        rate = float(speed.rstrip("x"))
    except ValueError:
        rate = 0.0
    eta = ""
    if rate > 0 and done > 0:
        left = int(max(total - done, 0) / rate)
        h, m, sec = left // 3600, left // 60 % 60, left % 60
        eta = f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"
    return pct, speed, eta


def ffprobe_duration(path) -> float | None:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nk=1:nw=1", str(path)],
            capture_output=True, text=True,
        )
        return float((r.stdout or "").strip())
    except (OSError, ValueError, TypeError):
        return None


def hw_bitrate_k(video) -> int:
    """Hardware-encoder bitrate for this video: 8 Mbps at 1080p30, scaled by pixels^0.75
    and fps^0.6 (bigger frames/more frames need more bits, but less than linearly) —
    ~4.4M at 720p, ~23M at 4K, ~12M at 1080p60. 8 Mbps if the size can't be read.

    Capped at 3x the source's own bitrate: a re-encode can't add detail the source lacks,
    so a 0.4 Mbps 720p download burned at 4.4M came out 8.5x bigger for nothing. At 3x,
    VideoToolbox scores SSIM ~0.994 against the source."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,avg_frame_rate,bit_rate:format=bit_rate",
                            "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, timeout=30)
        lines = (r.stdout or "").strip().splitlines()
        w, h, rate, *rest = lines[0].split(",")
        num, _, den = rate.partition("/")
        fps = float(num) / float(den or 1)
        pixels = int(w) * int(h) / (1920 * 1080)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, ZeroDivisionError):
        return 8000
    fps = min(max(fps, 24.0), 60.0) / 30 if fps > 0 else 1.0
    k = int(min(max(8000 * pixels ** 0.75 * fps ** 0.6, 1500), 50000))
    # the video stream's bitrate, else the whole file's (webm/mkv streams often have none)
    for v in [*rest[:1], *lines[1:2]]:
        if v.strip().isdigit() and int(v) > 0:
            return min(k, max(3 * int(v) // 1000, 500))
    return k


def _style_line(name: str, st: dict, size: int, alignment: int, margin_v: int) -> str:
    font = re.sub(r"[,\r\n{}\\]", " ", str(st["font"])).strip()[:64] or BUNDLED_FONT  # one ASS field
    return (f"Style: {name},{font},{size},{st['primary_colour']},&H000000FF,"
            f"{st['outline_colour']},&H64000000,0,0,0,0,100,100,0,0,1,"
            f"{st['outline']},{st['shadow']},{alignment},30,30,{margin_v},1")


def srt_to_ass(srt_path, out_ass, style: dict | None = None, *, style_name: str = "Bottom",
               alignment: int = 2, size: int | None = None, margin_v: int | None = None) -> bool:
    """Convert SRT to ASS via ffmpeg, then inject a custom style block directly.

    ``alignment`` follows the ASS numpad convention (2 = bottom-centre, 8 = top-centre).
    """
    st = {**DEFAULT_STYLE, **(style or {})}
    size = size or st["font_size"]
    margin_v = st["margin_v"] if margin_v is None else margin_v
    out_ass = Path(out_ass)
    raw = out_ass.with_suffix(".raw.ass")
    if call_ffmpeg("-i", str(srt_path), str(raw)) != 0 or not raw.exists():
        return False
    text = raw.read_text(encoding="utf-8", errors="replace")
    lines_out, state = [], "copy"
    for line in text.splitlines():
        if line.strip().startswith("[V4+ Styles]"):
            lines_out += [
                "[V4+ Styles]",
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
                "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
                "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
                _style_line(style_name, st, size, alignment, margin_v),
            ]
            state = "skip_styles"
            continue
        if state == "skip_styles":
            if line.strip().startswith("["):
                state = "copy"
            else:
                continue
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            if len(parts) >= 4:
                parts[3] = style_name
                line = ",".join(parts)
        lines_out.append(line)
    out_ass.write_text("\n".join(lines_out), encoding="utf-8")
    raw.unlink(missing_ok=True)
    return True


def merge_dual_ass(ass_bottom, ass_top, out_ass) -> bool:
    """Merge two ASS files: primary language on the bottom, secondary on top."""
    bot = Path(ass_bottom).read_text(encoding="utf-8", errors="replace").splitlines()
    top = Path(ass_top).read_text(encoding="utf-8", errors="replace").splitlines()
    top_style = next((line for line in top if line.startswith("Style:")), None)
    top_events = [line for line in top if line.startswith("Dialogue:")]
    out, styles_added = [], False
    for line in bot:
        out.append(line)
        if line.startswith("Style:") and not styles_added and top_style:
            out.append(top_style)
            styles_added = True
    out += top_events
    Path(out_ass).write_text("\n".join(out), encoding="utf-8")
    return True


def _ass_escape(value) -> str:
    """Escape a path for -vf: ffmpeg unescapes twice (filter option, then filtergraph),
    so ':' and quotes (Windows C:, names like "a, b's [1]") survive both levels."""
    v = re.sub(r"([\\':])", r"\\\1", str(value))          # level 1: option value
    return re.sub(r"([\\'\[\],;])", r"\\\1", v)         # level 2: filtergraph


def ass_filter_expr(ass_path) -> str:
    # shaping=complex is REQUIRED for correct Arabic letter joining and RTL.
    expr = f"ass={_ass_escape(ass_path)}:shaping=complex"
    if BUNDLED_FONTS_DIR.is_dir():   # let libass use the bundled fonts with no system install
        expr += f":fontsdir={_ass_escape(BUNDLED_FONTS_DIR)}"
    return expr


_AUDIO_K = 192   # the burn's AAC bitrate


def compute_bitrate_k(video, max_size_mb: float, audio_k: int = _AUDIO_K) -> int | None:
    """Video bitrate (kbps) that keeps the burned file at/under ``max_size_mb``, in
    decimal MB (10^6 bytes: under the limit whichever MB a service means)."""
    dur = ffprobe_duration(video)
    if not dur:
        return None
    total_k = max_size_mb * 8000 / dur * 0.97      # 3% for container overhead / rate wobble
    return max(int(total_k - audio_k), 250)


# veryfast vs medium at the same CRF on 1080p: ~1.9x faster, SSIM within 0.001, file
# about the same size. medium spent the extra time on compression nobody asked for.
_X264_PRESET = "veryfast"


def _encoder_args(crf: int, hwaccel: str | None, bitrate_k: int | None,
                  video=None) -> list[str]:
    """``hwaccel``: an HWENC name, 'auto', or 'cpu' (x264). Unset -> VideoToolbox on
    macOS (13.5 s vs 23.7 s per 1080p minute, same SSIM, ~40% bigger), x264 elsewhere."""
    if bitrate_k:   # a size target: x264 (VideoToolbox ignores low bitrates: 50 MB for 10)
        return ["-c:v", "libx264", "-preset", _X264_PRESET, "-b:v", f"{bitrate_k}k",
                "-maxrate", f"{int(bitrate_k * 1.4)}k", "-bufsize", f"{bitrate_k * 2}k"]
    choice = str(hwaccel or "").lower() or ("auto" if sys.platform == "darwin" else "")
    if choice == "auto":
        choice = detect_hwaccel()
    hw = HWENC.get(choice, "")
    if hw:
        return ["-c:v", hw, "-b:v", f"{hw_bitrate_k(video) if video else 8000}k"]
    return ["-c:v", "libx264", "-preset", _X264_PRESET, "-crf", str(crf)]


WAITING = "بانتظار دور الترميز · Waiting to encode"


_BURNED_TAG = "tarjim-burned"   # in the file itself: known after its job card is gone


def is_burned(path) -> bool:
    """Was this video made by ``burn`` (its subtitles are in the picture)?"""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=grouping",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.stdout.strip() == _BURNED_TAG


def burn(video, ass_file, out_path, *, crf: int = 18, hwaccel: str | None = None,
         max_size_mb: float | None = None, on_progress=None, cancel=None) -> bool:
    """Burn an ASS subtitle file into the video with full Arabic shaping.
    ``on_progress(percent, speed, eta)`` follows the encode; setting the ``cancel``
    event stops it (also while queued) and removes the partial file."""
    duration = ffprobe_duration(video)
    bitrate = compute_bitrate_k(video, max_size_mb) if max_size_mb else None
    enc = _encoder_args(crf, hwaccel, bitrate, video)
    # one re-encode at a time: parallel downloads, serial CPU-heavy burns
    if not _ENCODE_SLOT.acquire(blocking=False):
        if on_progress:
            on_progress(0.0, WAITING, "")
        while not _ENCODE_SLOT.acquire(timeout=0.5):
            if cancel is not None and cancel.is_set():
                return False          # never started: an earlier burned file stays
    # encode next to the target and swap in on success: a failed re-burn keeps the old one
    out_path = Path(out_path)
    tmp = out_path.with_name(f".{out_path.stem}.part{out_path.suffix}")
    ok = False
    try:
        for _attempt in range(2):
            code = call_ffmpeg("-i", str(video), "-vf", ass_filter_expr(ass_file), *enc,
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{_AUDIO_K}k",
                           "-metadata", f"grouping={_BURNED_TAG}",
                           "-movflags", "+faststart", str(tmp),
                           on_progress=on_progress, duration=duration, cancel=cancel)
            ok = code == 0 and tmp.exists()
            limit = max_size_mb * 1e6 if max_size_mb else 0
            if _attempt or not (ok and bitrate and limit and tmp.stat().st_size > limit):
                break
            # one-pass x264 can still overshoot: redo once, scaled down by the miss
            bitrate = max(int(bitrate * limit / tmp.stat().st_size * 0.95), 200)
            enc = _encoder_args(crf, hwaccel, bitrate, video)
            ok = False
        if ok:
            os.replace(tmp, out_path)
    finally:
        _ENCODE_SLOT.release()
        tmp.unlink(missing_ok=True)   # canceled / failed / Ctrl+C: no half-written video
    return ok


def burn_subtitles(video, srt, out_path, *, style: dict | None = None, crf: int = 18,
                   hwaccel: str | None = None, max_size_mb: float | None = None,
                   secondary_srt=None, on_progress=None, cancel=None) -> bool:
    """High-level: SRT(s) -> styled ASS (optionally dual) -> burned MP4.

    With ``secondary_srt`` the primary language is placed on the bottom and the
    secondary on top (smaller), both burned into the frame.
    """
    with tempfile.TemporaryDirectory(prefix="tarjim_burn_") as td:
        ass = _styled_ass(Path(td), srt, style, secondary_srt)
        if ass is None:
            return False
        return burn(video, ass, out_path, crf=crf, hwaccel=hwaccel, max_size_mb=max_size_mb,
                    on_progress=on_progress, cancel=cancel)


@functools.lru_cache(maxsize=1)
def detect_hwaccel() -> str:
    """The first hardware H.264 backend that actually encodes here ('' if none).

    Listed encoders can still fail (no GPU/driver), so each candidate encodes one
    tiny test frame; the answer is cached for the process.
    """
    try:
        listed = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                                capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    order = ("videotoolbox",) if sys.platform == "darwin" else ("nvenc", "qsv", "vaapi", "amf")
    for hw in order:
        if HWENC[hw] in listed and call_ffmpeg(
                "-f", "lavfi", "-i", "color=s=256x144:d=0.1", "-frames:v", "1",
                "-c:v", HWENC[hw], "-f", "null", "-") == 0:
            return hw
    return ""


# ISO 639-1 -> 639-2 for the container language tag (players show these names).
_ISO3 = {"ar": "ara", "en": "eng", "fr": "fre", "de": "ger", "es": "spa", "tr": "tur",
         "zh": "chi", "ru": "rus", "fa": "per", "ur": "urd", "id": "ind", "ms": "may",
         "it": "ita", "pt": "por", "ja": "jpn", "ko": "kor", "hi": "hin", "nl": "dut"}


def mux_subs(video, tracks: list[tuple[str, Path]]) -> bool:
    """Add subtitle files to ``video`` as selectable (soft) tracks, in place.

    Streams are copied (no re-encode). ``tracks`` is [(lang, srt_path)]; a lang like
    ``ar+en`` (a merged bilingual track) is tagged with its first language and titled.
    """
    video = Path(video)
    if not tracks:
        return True
    codec = {".mkv": "srt", ".webm": "webvtt"}.get(video.suffix.lower(), "mov_text")
    tmp = video.with_name(f".{video.stem}.mux{video.suffix}")
    args: list[str] = ["-i", str(video)]
    for _lang, path in tracks:
        args += ["-i", str(path)]
    args += ["-map", "0:v?", "-map", "0:a?"]
    for i in range(len(tracks)):
        args += ["-map", f"{i + 1}:0"]
    args += ["-c", "copy", "-c:s", codec]
    for i, (lang, _path) in enumerate(tracks):
        first = lang.split("+", 1)[0].lower()
        args += [f"-metadata:s:s:{i}", f"language={_ISO3.get(first, first)}",
                 f"-metadata:s:s:{i}", f"title={lang.upper()}"]
    args += ["-disposition:s:0", "default"]
    if codec == "mov_text":
        args += ["-movflags", "+faststart"]
    if call_ffmpeg(*args, str(tmp)) != 0 or not tmp.exists():
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, video)
    return True


SAMPLE_AR = "مرحباً بكم — هذا نصٌّ تجريبيٌّ للمعاينة"
SAMPLE_EN = "Preview — check the font, size and colours"


def _write_srt(path: Path, text: str) -> Path:
    path.write_text(f"1\n00:00:00,000 --> 00:00:05,000\n{text}\n", encoding="utf-8")
    return path


def _styled_ass(work: Path, primary_srt, style: dict | None, secondary_srt=None) -> Path | None:
    """SRT(s) -> the styled (optionally dual) ASS file used for burns and previews."""
    main = work / "p.ass"
    if not srt_to_ass(primary_srt, main, style, style_name="Bottom", alignment=2):
        return None
    if secondary_srt is None:
        return main
    top, dual = work / "t.ass", work / "d.ass"
    size = {**DEFAULT_STYLE, **(style or {})}["font_size_top"]
    if (srt_to_ass(secondary_srt, top, style, style_name="Top", alignment=8, size=size, margin_v=16)
            and merge_dual_ass(main, top, dual)):
        return dual
    return main


def render_style_card(out_png, style: dict | None = None, *, ar_text: str | None = None,
                      en_text: str | None = None, dual: bool = False) -> bool:
    """One 1280x720 frame showing the subtitle style with sample text — no network,
    catches empty-box fonts, wrong colours and bad positions before a full encode."""
    with tempfile.TemporaryDirectory(prefix="tarjim_card_") as td:
        work = Path(td)
        ar = _write_srt(work / "s.ar.srt", ar_text or SAMPLE_AR)
        en = _write_srt(work / "s.en.srt", en_text or SAMPLE_EN) if dual else None
        ass = _styled_ass(work, ar, style, en)
        return bool(ass) and call_ffmpeg(
            "-f", "lavfi", "-i", "color=c=0x1e1e2e:s=1280x720:d=1",
            "-vf", ass_filter_expr(ass), "-frames:v", "1", str(out_png)) == 0 \
            and Path(out_png).exists()


def render_frame(source: str, at_sec: float, out_png, primary_srt, style: dict | None = None,
                 secondary_srt=None) -> bool:
    """Burn the subtitle onto ONE frame of ``source`` (a file or a media URL) at ``at_sec``."""
    with tempfile.TemporaryDirectory(prefix="tarjim_prev_") as td:
        ass = _styled_ass(Path(td), primary_srt, style, secondary_srt)
        return bool(ass) and call_ffmpeg(
            "-ss", f"{max(at_sec, 0):.2f}", "-i", str(source), "-vf", ass_filter_expr(ass),
            "-frames:v", "1", str(out_png)) == 0 and Path(out_png).exists()
