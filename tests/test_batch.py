"""Concurrent batch download: correctness + proof of real parallelism."""
from __future__ import annotations

import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.batch import download_many  # noqa: E402
from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.store import Store  # noqa: E402


class TrackEng:
    """Shared across workers; records how many downloads overlap."""
    name = "fake"

    def __init__(self):
        self._lock = threading.Lock()
        self.active = 0
        self.peak = 0

    def download(self, *a, **k):
        with self._lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
        time.sleep(0.1)
        with self._lock:
            self.active -= 1
        return EngineResult(ok=True, files=["/x/f.mp4"])


def test_runs_concurrently_and_all_complete(tmp_path):
    db = str(tmp_path / "t.db")
    eng = TrackEng()  # one shared instance -> its counter sees real overlap

    def fac(st, out):
        return Orchestrator(st, out, ytdlp=eng, http=eng)

    urls = [f"https://v/{i}.mp4" for i in range(4)]
    res = download_many(db, str(tmp_path), urls, max_workers=4, orch_factory=fac)
    assert len(res) == 4 and all(r.get("state") == "completed" for r in res)
    assert eng.peak >= 2, f"no overlap observed (peak={eng.peak})"  # actually ran in parallel
    with Store(db) as st:
        assert len(st.list()) == 4


def test_bad_url_reported_not_raised(tmp_path):
    def fac(st, out):
        return Orchestrator(st, out, ytdlp=TrackEng(), http=TrackEng())

    res = download_many(str(tmp_path / "t.db"), str(tmp_path), ["-evil", "ftp://x/y"],
                        max_workers=2, orch_factory=fac)
    assert len(res) == 2 and all(r.get("error") for r in res)


def test_shared_name_is_numbered_per_item(tmp_path):
    """-n on several URLs: each item gets its position, instead of all writing one file."""
    from tarjim.core.batch import number_shared_names
    seen = []

    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, **k):
            seen.append((opts.get("name_prefix"), opts.get("name")))
            return EngineResult(ok=True, files=[])

    def fac(st, out):
        return Orchestrator(st, out, ytdlp=Eng(), http=Eng())

    download_many(str(tmp_path / "t.db"), str(tmp_path), ["https://v/a", "https://v/b"],
                  opts={"name": "درس"}, max_workers=1, orch_factory=fac)
    assert sorted(seen) == [("01 - ", "درس"), ("02 - ", "درس")]

    assert number_shared_names([{"name": "a"}, {"name": "b"}, {}]) == [{"name": "a"}, {"name": "b"}, {}]
    got = number_shared_names([{"name": "x", "name_prefix": "07 - "}, {"name": "x"}], start=5)
    assert [o["name_prefix"] for o in got] == ["07 - ", "06 - "]       # an explicit prefix stays
