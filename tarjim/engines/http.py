"""Direct HTTP(S) downloader with Range-based resume (stdlib only).

Used for direct media URLs (a plain .mp4, etc.). yt-dlp handles everything
else. URLs are validated through the security arg-guard first.
"""
from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .. import __version__
from ..security import guard_url, sanitize_filename
from .base import EngineResult, ProgressEvent

_UA = f"Tarjim/{__version__} (+https://tarjim.io)"
_CHUNK = 1 << 16


# mimetypes depends on the OS (Windows doesn't know .mkv), so media types are listed here
_MEDIA_EXT = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".ts", ".flv", ".wmv", ".mpg",
              ".mpeg", ".3gp", ".m4a", ".mp3", ".aac", ".opus", ".ogg", ".flac", ".wav",
              ".srt", ".vtt", ".ass", ".bin"}


def _known_ext(name: str) -> str:
    """The name's extension if it is a real file type ('.mp4', '.mkv'), else ''."""
    ext = os.path.splitext(name)[1]
    return ext if ext and (ext.lower() in _MEDIA_EXT or mimetypes.guess_type("x" + ext)[0]) else ""


def _real_ext(content_type: str, head: bytes) -> str:
    """The media extension for a download whose URL has none (signed CDN links such as
    Coursera/CloudFront): the server's video/audio Content-Type, else the file's own
    first bytes. '' when neither says (the file stays .bin)."""
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    if mime.startswith(("video/", "audio/")):
        ext = {"video/x-matroska": ".mkv", "audio/mp4": ".m4a"}.get(mime) \
            or mimetypes.guess_extension(mime) or ""
        if ext:
            return ext
    if head[4:8] == b"ftyp":
        return ".m4a" if head[8:11] == b"M4A" else ".mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":       # EBML: Matroska / WebM
        return ".webm" if b"webm" in head[:64] else ".mkv"
    return ""


class _GuardedRedirect(HTTPRedirectHandler):
    """Each redirect hop passes the same URL guard as the first URL (no ftp:// or file://)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        guard_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener(proxy):
    handlers = [_GuardedRedirect()]
    if proxy:   # replaces the environment's proxies, like yt-dlp's --proxy
        handlers.append(ProxyHandler({"http": str(proxy), "https": str(proxy)}))
    return build_opener(*handlers)


class HttpEngine:
    name = "http"

    @staticmethod
    def _dest_name(safe_url: str, opts: dict) -> str:
        """Pick a safe filename; infer the extension from the URL when the
        chosen name has none (so `-n 'فيديو'` on a .mp4 URL yields `.mp4`)."""
        url_base = os.path.basename(safe_url.split("?", 1)[0])
        url_ext = _known_ext(url_base)
        name = opts.get("name") or url_base or "download"
        if not _known_ext(name):   # "Lec 1.2": '.2' is part of the name, not a type
            name += url_ext or ".bin"
        return sanitize_filename(str(opts.get("name_prefix") or "") + name)

    @staticmethod
    def _finish(part: Path, dest: Path, content_type: str, safe: str) -> EngineResult:
        if dest.suffix == ".bin":   # no extension in the URL or name: ask the content
            with open(part, "rb") as f:
                ext = _real_ext(content_type, f.read(64))
            if ext:
                dest = dest.with_suffix(ext)
        os.replace(part, dest)
        return EngineResult(ok=True, files=[str(dest)], cmd_redacted=f"GET {safe}")

    def download(self, url, out_dir, opts, on_progress=None, cancel=None) -> EngineResult:
        try:
            safe = guard_url(url)
        except Exception as e:  # noqa: BLE001
            return EngineResult(ok=False, error=f"unsafe url: {e}")

        dest = Path(out_dir) / self._dest_name(safe, opts)
        part = dest.with_suffix(dest.suffix + ".part")
        dest.parent.mkdir(parents=True, exist_ok=True)

        pos = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": _UA}
        if pos:
            headers["Range"] = f"bytes={pos}-"

        try:
            req = Request(safe, headers=headers)
            try:
                resp = _opener(opts.get("proxy")).open(req, timeout=opts.get("timeout", 30))  # nosec B310 (guard_url on every hop)
            except HTTPError as e:
                if e.code != 416 or not pos:
                    raise
                # nothing after byte `pos`: the .part is the whole file (we stopped before the rename) ...
                if (e.headers.get("Content-Range") or "").rpartition("/")[2] == str(pos):
                    return self._finish(part, dest, "", safe)
                part.unlink()      # ... or the file on the server changed: start over
                return self.download(url, out_dir, opts, on_progress, cancel)
            with resp as r:
                # If the server ignored Range (200 not 206), restart cleanly.
                if pos and getattr(r, "status", 200) == 200:
                    pos = 0
                clen = r.headers.get("Content-Length")
                total = (int(clen) + pos) if clen else 0
                mode = "ab" if pos else "wb"
                done = pos
                with open(part, mode) as f:
                    while True:
                        if cancel is not None and cancel.is_set():
                            return EngineResult(ok=False, error="canceled",
                                                cmd_redacted=f"GET {safe}")
                        buf = r.read(_CHUNK)
                        if not buf:
                            break
                        f.write(buf)
                        done += len(buf)
                        if on_progress and total:
                            on_progress(ProgressEvent(percent=done * 100.0 / total,
                                                      stage="downloading", raw=f"{done}/{total}"))
            if done < total:   # read() ends quietly when the connection drops; .part stays, Retry resumes it
                return EngineResult(ok=False, cmd_redacted=f"GET {safe}",
                                    error=f"connection lost at {done} of {total} bytes — Retry resumes it")
            return self._finish(part, dest, r.headers.get("Content-Type", ""), safe)
        except Exception as e:  # noqa: BLE001
            return EngineResult(ok=False, error=str(e), cmd_redacted=f"GET {safe}")
