"""Engine adapter interface and shared value types."""
from __future__ import annotations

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


@dataclass
class EngineResult:
    ok: bool
    files: list[str] = field(default_factory=list)
    error: str = ""
    cmd_redacted: str = ""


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
