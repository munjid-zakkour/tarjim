"""Engine adapter interface and shared value types."""
from __future__ import annotations

import atexit
import os
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ProgressEvent:
    percent: float | None = None   # 0..100
    speed: str = ""
    eta: str = ""
    stage: str = ""                   # downloading | postprocessing | ...
    raw: str = ""
    title: str = ""                   # the item's title, when the engine reports it


@dataclass
class EngineResult:
    ok: bool
    files: list[str] = field(default_factory=list)
    error: str = ""
    cmd_redacted: str = ""
    skipped: bool = False      # already in the download archive: nothing was fetched
    skipped_id: str = ""       # ... and the site's id of that video
    reused: list[str] = field(default_factory=list)   # files already on disk, not fetched now


ProgressCb = Callable[[ProgressEvent], None]


class Engine(Protocol):
    name: str

    def download(
        self,
        url: str,
        out_dir: str,
        opts: dict,
        on_progress: ProgressCb | None = None,
        cancel: object | None = None,   # threading.Event-like (.is_set())
    ) -> EngineResult:
        ...


# ---- running an engine CLI ---------------------------------------------------

_live: set[subprocess.Popen] = set()


def _stop(proc: subprocess.Popen) -> None:
    """Stop the engine and what it started (yt-dlp's ffmpeg merger, aria2c...)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],  # noqa: S607
                           capture_output=True, check=False)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001 (already gone / still alive: force it)
        try:
            os.killpg(proc.pid, signal.SIGKILL) if os.name != "nt" else proc.kill()
        except Exception:  # noqa: BLE001, S110
            pass


@atexit.register
def _stop_all() -> None:   # Tarjim exits (Quit, Ctrl+C): no engine keeps writing a .part
    for proc in list(_live):
        _stop(proc)


def run_lines(argv: list[str], cancel, on_line: Callable[[str], None]) -> tuple[int | None, list[str]]:
    """Run an engine, calling ``on_line`` for each output line (read as UTF-8, so Arabic
    titles work on Windows too). Returns (exit code or None if canceled, last 40 lines).
    The engine gets its own process group so a cancel also stops its children."""
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            bufsize=1, encoding="utf-8", errors="replace",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"},   # yt-dlp/gallery-dl print UTF-8
                            **group)
    _live.add(proc)
    tail: list[str] = []
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\n")
            tail.append(line)
            del tail[:-40]
            if cancel is not None and cancel.is_set():
                _stop(proc)
                return None, tail
            on_line(line)
        return proc.wait(), tail
    except BaseException:   # Ctrl+C / an error in on_line: the engine's group doesn't get SIGINT
        _stop(proc)
        raise
    finally:
        _live.discard(proc)
