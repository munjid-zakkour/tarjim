"""Background download helper shared by the TUI (kept UI-free so it is testable).

Adds the job (so an id exists immediately), then runs it on a daemon thread
with its own Store connection (SQLite objects are per-thread).
"""
from __future__ import annotations

import threading

from ..core.orchestrator import Orchestrator
from ..store import Store


def _default_factory(store: Store, out_dir: str) -> Orchestrator:
    return Orchestrator(store, out_dir)


def spawn_download(db_path, out_dir: str, url: str, orch_factory=None):
    """Return (job_id, cancel_event, thread). Raises on an unsafe/invalid URL."""
    factory = orch_factory or _default_factory
    with Store(db_path) as st:               # add in this thread → immediate id
        job = factory(st, out_dir).add(url)
    cancel = threading.Event()

    def _work():
        with Store(db_path) as st2:
            factory(st2, out_dir).run(job, {}, cancel=cancel)

    thread = threading.Thread(target=_work, daemon=True)
    thread.start()
    return job.id, cancel, thread
