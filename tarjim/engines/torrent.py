"""Torrent/magnet engine via aria2c (hardened subprocess).

aria2c handles magnet links and .torrent files directly. --seed-time=0 means
we don't seed after the download completes.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from ..security import engine_args, guard_url
from .base import EngineResult, ProgressEvent

_PCT = re.compile(r"\((\d+)%\)")


class TorrentEngine:
    name = "torrent"

    def __init__(self, binary: str = "aria2c"):
        self.binary = binary

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def _build(self, url: str, out_dir: str, opts: dict):
        flags = [self.binary, "--seed-time=0", "--summary-interval=1",
                 "--bt-stop-timeout=1200", "-d", str(out_dir)]
        redacted = list(flags)
        if opts.get("proxy"):
            flags += ["--all-proxy", str(opts["proxy"])]
            redacted += ["--all-proxy", "***"]
        argv = engine_args(flags, [url], allow_magnet=True)
        return argv, " ".join(engine_args(redacted, [url], allow_magnet=True))

    def download(self, url, out_dir, opts, on_progress=None, cancel=None) -> EngineResult:
        if not self.available():
            return EngineResult(ok=False, error="aria2c is not installed")
        try:
            guard_url(url, allow_magnet=True)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            argv, cmd_redacted = self._build(url, out_dir, opts)
        except Exception as e:  # noqa: BLE001 (unsafe url)
            return EngineResult(ok=False, error=str(e))

        root = Path(out_dir)
        before = {p for p in root.rglob("*") if p.is_file()}
        tail: list[str] = []
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, bufsize=1)
        except Exception as e:  # noqa: BLE001
            return EngineResult(ok=False, error=str(e), cmd_redacted=cmd_redacted)

        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\n")
            tail.append(line)
            del tail[:-40]
            if cancel is not None and cancel.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:  # noqa: BLE001
                    proc.kill()
                return EngineResult(ok=False, error="canceled", cmd_redacted=cmd_redacted)
            m = _PCT.search(line)
            if m and on_progress:
                on_progress(ProgressEvent(percent=float(m.group(1)), stage="downloading", raw=line))
        code = proc.wait()
        new = sorted(str(p) for p in root.rglob("*")
                     if p.is_file() and p not in before and not p.name.endswith(".aria2"))
        if code == 0:
            return EngineResult(ok=True, files=new, cmd_redacted=cmd_redacted)
        return EngineResult(ok=False, files=new, error="\n".join(tail[-5:]) or f"exit {code}",
                            cmd_redacted=cmd_redacted)
