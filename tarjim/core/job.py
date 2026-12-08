"""Download job model and its state machine.

States:  queued → probing → ready → downloading → paused
                                   ↘ postprocessing → completed
         (any active) → canceled ;  failed → queued (retry)

The transition table is the single source of truth; the store persists the
state so an interrupted run is resumable.
"""
from __future__ import annotations

import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import StrEnum


class JobState(StrEnum):
    QUEUED = "queued"
    PROBING = "probing"
    READY = "ready"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    POSTPROCESSING = "postprocessing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


S = JobState
# Allowed transitions (from -> set of permitted next states).
_TRANSITIONS: dict[JobState, set[JobState]] = {
    S.QUEUED:         {S.PROBING, S.CANCELED},
    S.PROBING:        {S.READY, S.FAILED, S.CANCELED},
    S.READY:          {S.DOWNLOADING, S.CANCELED},
    S.DOWNLOADING:    {S.PAUSED, S.POSTPROCESSING, S.FAILED, S.CANCELED},
    S.PAUSED:         {S.DOWNLOADING, S.CANCELED},
    S.POSTPROCESSING: {S.COMPLETED, S.FAILED, S.CANCELED},   # e.g. a canceled burn
    S.FAILED:         {S.QUEUED},          # retry
    S.COMPLETED:      set(),               # terminal
    S.CANCELED:       set(),               # terminal
}

TERMINAL = {S.COMPLETED, S.CANCELED}
# States that mean "work was in flight" — candidates for resume after a crash.
RESUMABLE = {S.QUEUED, S.PROBING, S.READY, S.DOWNLOADING, S.PAUSED, S.POSTPROCESSING}


# This process's run: a restarted container gets the same pid (often 1), so the pid
# alone would make the previous run's jobs look like ours.
RUN_ID = uuid.uuid4().hex


def owner_alive(pid: int, run: str | None = None) -> bool:
    """Is the process that owns a job (``Job.pid`` / ``Job.run``) still running?
    0 = unknown -> no. With ``run``, our own pid counts only for jobs of this run."""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return run is None or run == RUN_ID
    if os.name == "nt":   # os.kill would terminate it on Windows: ask, don't signal
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259          # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True        # exists, owned by another user
    return True


class InvalidTransition(ValueError):
    """Raised on an illegal state transition."""


def can_transition(frm: JobState, to: JobState) -> bool:
    return to in _TRANSITIONS.get(frm, set())


@dataclass
class Job:
    url: str
    kind: str = "video"                 # video | playlist | course | batch
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: JobState = JobState.QUEUED
    format_sel: str = ""
    progress: float = 0.0               # 0..100
    speed: str = ""
    eta: str = ""
    out_dir: str = ""
    files: list[str] = field(default_factory=list)
    engine: str = "yt-dlp"
    engine_cmd_redacted: str = ""
    error: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    opts: dict = field(default_factory=dict)  # download options, so resume/retry keep them
    pid: int = 0      # the process working on it: a dead one means it was interrupted
    run: str = ""     # that process's RUN_ID (tells a reused pid apart)
    title: str = ""   # the video's title, once the engine reports it

    def transition(self, to: JobState) -> Job:
        to = JobState(to)
        if not can_transition(self.state, to):
            raise InvalidTransition(f"{self.state.value} → {to.value} is not allowed")
        self.state = to
        self.updated_at = time.time()
        return self

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL

    @property
    def is_resumable(self) -> bool:
        return self.state in RESUMABLE

    def to_dict(self) -> dict:
        d = asdict(self)
        d["state"] = self.state.value
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Job:
        d = dict(d)
        d["state"] = JobState(d.get("state", "queued"))
        d.setdefault("files", [])
        d.setdefault("opts", {})
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
