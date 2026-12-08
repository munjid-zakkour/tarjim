"""Bounded-concurrency download of many URLs.

Each worker opens its own Store (SQLite objects are per-thread), so N jobs
run at once without sharing a connection.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..store import Store
from .orchestrator import Orchestrator


def _default_factory(store: Store, out_dir: str) -> Orchestrator:
    return Orchestrator(store, out_dir)


def number_prefix(i: int, start: int, total: int) -> str:
    """'01 - ' style prefix for item ``i`` (0-based); width grows with the count."""
    return f"{start + i:0{max(2, len(str(start + total - 1)))}d} - "


def download_many(db_path, out_dir: str, urls, opts=None, max_workers: int = 3,
                  orch_factory=None, number_start: int | None = None) -> list[dict]:
    """Run `urls` with up to `max_workers` concurrent downloads. Returns a
    result dict per URL (the completed/failed job, or {url, error}).
    ``number_start`` prefixes file names with their position (01 - …)."""
    opts = opts or {}
    factory = orch_factory or _default_factory
    urls = list(urls)

    def work(i: int, url: str) -> dict:
        o = dict(opts)
        if number_start is not None:
            o["name_prefix"] = number_prefix(i, number_start, len(urls))
        with Store(db_path) as st:
            orch = factory(st, out_dir)
            job = orch.add(url, **o)         # raises on an unsafe/invalid URL
            orch.run(job, o)
            got = st.get(job.id)
            return got.to_dict() if got else {"url": url, "error": "lost"}

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as ex:
        futures = [(u, ex.submit(work, i, u)) for i, u in enumerate(urls)]
        for url, fut in futures:
            try:
                results.append(fut.result())
            except Exception as e:  # noqa: BLE001 (unsafe URL / engine error)
                results.append({"url": url, "error": str(e)})
    return results
