"""gallery-dl engine adapter — image galleries (hardened subprocess, H1).

Same safety posture as the yt-dlp adapter: argument arrays, ``--`` before the
URL, URL may not start with ``-``, secrets redacted from the kept command.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from ..security import engine_args, guard_url, is_within_root
from .base import EngineResult, ProgressEvent, run_lines


class GalleryDlEngine:
    name = "gallery-dl"

    def __init__(self, binary: str = "gallery-dl"):
        self.binary = binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def _build(self, url: str, out_dir: str, opts: dict):
        flags = [self.binary, "--no-colors", "-D", str(out_dir)]
        redacted = list(flags)
        if opts.get("cookies"):
            flags += ["--cookies-from-browser", str(opts["cookies"])]
            redacted += ["--cookies-from-browser", "***"]
        if opts.get("proxy"):
            flags += ["--proxy", str(opts["proxy"])]
            redacted += ["--proxy", "***"]
        argv = engine_args(flags, [url])
        return argv, " ".join(engine_args(redacted, [url]))

    def download(self, url, out_dir, opts, on_progress=None, cancel=None) -> EngineResult:
        if not self.available():
            return EngineResult(ok=False, error="gallery-dl is not installed")
        try:
            guard_url(url)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            argv, cmd_redacted = self._build(url, out_dir, opts)
        except Exception as e:  # noqa: BLE001 (unsafe url)
            return EngineResult(ok=False, error=str(e))

        files: list[str] = []

        def _line(line: str) -> None:
            # gallery-dl prints one path per downloaded file.
            cand = line.strip().lstrip("| ").strip()
            if cand and Path(cand).is_file() and is_within_root(cand, [out_dir]):
                files.append(cand)
            if on_progress and files:
                on_progress(ProgressEvent(stage="downloading", raw=line))

        try:
            code, tail = run_lines(argv, cancel, _line)
        except OSError as e:
            return EngineResult(ok=False, error=str(e), cmd_redacted=cmd_redacted)
        if code is None:
            return EngineResult(ok=False, error="canceled", cmd_redacted=cmd_redacted)
        files = list(dict.fromkeys(files))
        if code == 0:
            return EngineResult(ok=True, files=files, cmd_redacted=cmd_redacted)
        return EngineResult(ok=False, files=files, error="\n".join(tail[-5:]) or f"exit {code}",
                            cmd_redacted=cmd_redacted)
