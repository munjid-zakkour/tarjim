"""yt-dlp queries that download no video: list a playlist's entries, probe a URL's
formats and subtitle tracks, fetch only subtitles, resolve a direct media URL."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ..security import engine_args, guard_url
from .lang import sub_lang_of


def ytdlp_list_entries(url: str, binary: str = "yt-dlp") -> list[tuple[str, str]]:
    """List a playlist/channel's entries without downloading (flat)."""
    guard_url(url)
    argv = engine_args(
        [binary, "--flat-playlist", "--no-warnings", "--ignore-config",
         "--print", "%(id)s\t%(webpage_url)s"],
        [url],
    )
    out = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    entries: list[tuple[str, str]] = []
    for line in out.stdout.splitlines():
        if "\t" in line:
            eid, eurl = line.split("\t", 1)
            eid, eurl = eid.strip(), eurl.strip()
            if eid and eurl:
                entries.append((eid, eurl))
    return entries


def subtitle_tracks(info: dict) -> list[dict]:
    """Subtitle tracks a video offers, from a yt-dlp info dict: uploaded ones first,
    then auto-generated captions — the speech-language original, then YouTube's
    machine translations. Each: {lang, name, auto, translated}."""
    tracks = [{"lang": lang, "name": (fmts or [{}])[0].get("name") or lang,
               "auto": False, "translated": False}
              for lang, fmts in (info.get("subtitles") or {}).items() if lang != "live_chat"]
    tracks.sort(key=lambda t: (t["lang"].split("-")[0] not in ("ar", "en"), t["lang"]))
    auto = info.get("automatic_captions") or {}
    originals = {k[:-5] for k in auto if k.endswith("-orig")}
    rows = []
    for lang, fmts in auto.items():
        if lang.endswith("-orig"):
            continue
        name = (fmts or [{}])[0].get("name") or lang
        rows.append({"lang": lang, "name": name, "auto": True,
                     "translated": bool(originals) and lang not in originals})
    rows.sort(key=lambda t: (t["translated"], t["lang"] not in ("ar", "en"), t["lang"]))
    return tracks + rows


def ytdlp_probe(url: str, cookies: str | None = None, binary: str = "yt-dlp") -> dict:
    """ONE metadata request (no download): title, duration, the real video heights
    (highest first) and the available subtitle tracks."""
    guard_url(url)
    flags = [binary, "-J", "--no-playlist", "--no-warnings", "--ignore-config"]
    if cookies:
        flags += ["--cookies-from-browser", str(cookies)]
    out = subprocess.run(engine_args(flags, [url]), capture_output=True, text=True, timeout=120)
    try:
        info = json.loads(out.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"title": "", "duration": None, "heights": [], "subtitles": []}
    heights = {int(f["height"]) for f in (info.get("formats") or [])
               if f.get("height") and f.get("vcodec") not in (None, "none")}
    return {"title": info.get("title") or "", "duration": info.get("duration"),
            "heights": sorted(heights, reverse=True), "subtitles": subtitle_tracks(info)}


def ytdlp_formats(url: str, binary: str = "yt-dlp") -> list[int]:
    """Real video heights this URL offers, highest first (for the quality picker)."""
    return ytdlp_probe(url, binary=binary)["heights"]


def ytdlp_fetch_subs(url: str, dest, langs: str = "ar.*,en.*", cookies: str | None = None,
                     auto: bool = True, binary: str = "yt-dlp") -> dict[str, Path]:
    """Download ONLY the subtitles of ``url`` (no video) as SRT into ``dest``.
    Returns {lang: path}, Arabic first."""
    guard_url(url)
    flags = [binary, "--skip-download", "--write-subs", "--convert-subs", "srt", "--no-playlist",
             "--no-warnings", "--ignore-config", "--sub-langs", langs,
             "-o", str(Path(dest) / "v.%(ext)s")]
    if auto:
        flags.append("--write-auto-subs")
    if cookies:
        flags += ["--cookies-from-browser", str(cookies)]
    try:
        subprocess.run(engine_args(flags, [url]), capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return {}
    found: dict[str, Path] = {}
    for p in sorted(Path(dest).glob("v*.srt")):
        found.setdefault(sub_lang_of(p), p)
    return dict(sorted(found.items(), key=lambda kv: kv[0] != "ar"))


def ytdlp_media_url(url: str, max_height: int = 720, cookies: str | None = None,
                    binary: str = "yt-dlp") -> str | None:
    """A direct (http/https) media URL for one frame grab — no download."""
    guard_url(url)
    flags = [binary, "-g", "--no-playlist", "--no-warnings", "--ignore-config",
             "-f", f"b[height<={max_height}]/bv*[height<={max_height}]/b"]
    if cookies:
        flags += ["--cookies-from-browser", str(cookies)]
    try:
        out = subprocess.run(engine_args(flags, [url]), capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    first = (out.stdout or "").strip().splitlines()[:1]
    return first[0] if first and first[0].startswith(("https://", "http://")) else None
