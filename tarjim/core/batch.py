"""Bounded-concurrency download of many URLs.

Each worker opens its own Store (SQLite objects are per-thread), so N jobs
run at once without sharing a connection.
"""
from __future__ import annotations

import posixpath
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from ..store import Store
from .orchestrator import Orchestrator


def read_url_list(text: str) -> list[str]:
    """URLs from a list file/box: one per line; blank lines and ``#`` comments skipped."""
    return [s for s in (ln.strip() for ln in text.splitlines()) if s and not s.startswith("#")]


def course_lectures(manifest) -> list[dict]:
    """Lectures of a course manifest (vidsub format): a bare list, or a dict with
    ``lectures`` (or ``items``). A string entry is a video URL; other entries are dropped."""
    raw = manifest
    if isinstance(manifest, dict):
        raw = manifest.get("lectures") or manifest.get("items") or []
    if not isinstance(raw, list):
        return []
    lectures = ({"video": lec} if isinstance(lec, str) else lec for lec in raw)
    return [lec for lec in lectures if isinstance(lec, dict)]


def lecture_url(lec: dict) -> str:
    return str(lec.get("video") or lec.get("url") or "")


def lecture_subs(lec: dict) -> list[str]:
    """A lecture's external subtitles as ``LANG=URL`` specs (``subs``/``subtitles``:
    a {lang: url} map or a list of specs)."""
    subs = lec.get("subs") or lec.get("subtitles") or {}
    if isinstance(subs, dict):
        return [f"{k}={v}" for k, v in subs.items()]
    return [str(s) for s in subs] if isinstance(subs, list) else []


def _default_factory(store: Store, out_dir: str) -> Orchestrator:
    return Orchestrator(store, out_dir)


def number_prefix(i: int, start: int, total: int) -> str:
    """'01 - ' style prefix for item ``i`` (0-based); width grows with the count."""
    return f"{start + i:0{max(2, len(str(start + total - 1)))}d} - "


def _file_key(url) -> str:
    """'https://cdn/a/video.mp4?sig=1' -> 'video.mp4' for a direct file link (it names the
    output), '' for a page URL such as YouTube's 'watch' (yt-dlp names those by title)."""
    base = posixpath.basename(urlsplit(str(url or "")).path)
    return base.lower() if posixpath.splitext(base)[1] else ""


def number_shared_names(opts_list: list[dict], start: int = 1, urls=None) -> list[dict]:
    """Items that would share one output name (``-n`` on several URLs, or direct links
    ending in the same file name) get their position as a prefix (01 - …), so they don't
    overwrite each other. Changes and returns the list."""
    urls = list(urls) if urls is not None else [None] * len(opts_list)
    keys = [o.get("name") or _file_key(u) for o, u in zip(opts_list, urls, strict=True)]
    seen = Counter(k for k in keys if k)
    for i, (o, k) in enumerate(zip(opts_list, keys, strict=True)):
        if k and seen[k] > 1 and not o.get("name_prefix"):
            o["name_prefix"] = number_prefix(i, start, len(opts_list))
    return opts_list


def download_many(db_path, out_dir: str, urls, opts=None, max_workers: int = 3,
                  orch_factory=None, number_start: int | None = None) -> list[dict]:
    """Run `urls` with up to `max_workers` concurrent downloads. Returns a
    result dict per URL (the completed/failed job, or {url, error}).
    ``number_start`` prefixes file names with their position (01 - …)."""
    opts = opts or {}
    factory = orch_factory or _default_factory
    urls = list(urls)

    per = [dict(opts) for _ in urls]
    if number_start is not None:
        for i, o in enumerate(per):
            o["name_prefix"] = number_prefix(i, number_start, len(urls))
    number_shared_names(per, urls=urls)

    def work(i: int, url: str) -> dict:
        o = per[i]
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
