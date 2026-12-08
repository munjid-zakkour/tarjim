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


def test_shared_list_and_manifest_parsers():
    """One reader for URL lists and course manifests, used by the CLI and the web page."""
    from tarjim.core.batch import course_lectures, lecture_subs, lecture_url, read_url_list

    assert read_url_list("# list\n https://a/1 \n\n#x\nhttps://a/2\n") == ["https://a/1", "https://a/2"]
    assert course_lectures(["https://v/1", 7, {"url": "https://v/2"}]) == [
        {"video": "https://v/1"}, {"url": "https://v/2"}]                 # bad entry dropped
    assert course_lectures({"items": ["https://v/1"]}) == [{"video": "https://v/1"}]
    assert course_lectures({"lectures": "nope"}) == [] and course_lectures(3) == []
    assert lecture_url({"url": "https://v/2"}) == "https://v/2" and lecture_url({}) == ""
    assert lecture_subs({"subtitles": {"ar": "https://s/ar.vtt"}}) == ["ar=https://s/ar.vtt"]
    assert lecture_subs({"subs": ["en=/tmp/en.srt"]}) == ["en=/tmp/en.srt"]
    assert lecture_subs({"subs": "x"}) == []


def test_web_course_list_form_still_rejects_local_paths():
    import json

    import pytest
    pytest.importorskip("fastapi")
    from tarjim.api.server import _expand

    manifest = [{"video": "https://c/1", "subs": ["ar=https://c/1.ar.vtt", "en=/etc/passwd", "x"]}]
    assert _expand("course", {"text": json.dumps(manifest)}) == [
        ("https://c/1", {"sub_file": ["ar=https://c/1.ar.vtt"], "burn": True})]



def test_direct_links_with_one_file_name_are_numbered():
    """Course CDNs often end every lecture in 'video.mp4': each gets its own file."""
    from tarjim.core.batch import number_shared_names

    urls = ["https://cdn/1/video.mp4?s=a", "https://cdn/2/VIDEO.mp4", "https://cdn/3/intro.mp4",
            "https://youtube.com/watch?v=a", "https://youtube.com/watch?v=b"]
    got = number_shared_names([{} for _ in urls], urls=urls)
    assert [o.get("name_prefix") for o in got] == ["01 - ", "02 - ", None, None, None]
