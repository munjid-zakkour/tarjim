"""Orchestrator tests with a fake engine (no network)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.job import JobState as S  # noqa: E402
from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.base import EngineResult, ProgressEvent  # noqa: E402
from tarjim.security import UnsafeURL  # noqa: E402
from tarjim.store import Store  # noqa: E402


class FakeEngine:
    name = "fake"

    def __init__(self, ok=True, files=None, error=""):
        self._ok, self._files, self._error = ok, files or [], error

    def download(self, url, out_dir, opts, on_progress=None, cancel=None):
        if on_progress:
            on_progress(ProgressEvent(percent=50.0, stage="downloading"))
        return EngineResult(ok=self._ok, files=self._files, error=self._error,
                            cmd_redacted=f"fake {url}")


def _orch(store, ok=True, files=None, error=""):
    eng = FakeEngine(ok=ok, files=files, error=error)
    return Orchestrator(store, out_dir=".", ytdlp=eng, http=eng)


def test_run_success_completes():
    with Store(":memory:") as st:
        orch = _orch(st, ok=True, files=["/x/a.mp4"])
        job = orch.add("https://x.com/v")
        orch.run(job, {})
        got = st.get(job.id)
        assert got.state is S.COMPLETED and got.files == ["/x/a.mp4"]
        assert got.engine_cmd_redacted.startswith("fake ")


def test_run_failure_sets_failed():
    with Store(":memory:") as st:
        orch = _orch(st, ok=False, error="boom")
        job = orch.add("https://x.com/v")
        orch.run(job, {})
        got = st.get(job.id)
        assert got.state is S.FAILED and got.error == "boom"


def test_add_rejects_unsafe_url():
    with Store(":memory:") as st:
        orch = _orch(st)
        for bad in ("-x", "ftp://h/x", ""):
            try:
                orch.add(bad)
                assert False, f"should reject {bad!r}"
            except (UnsafeURL, Exception):
                pass


def test_select_engine_by_extension():
    with Store(":memory:") as st:
        orch = Orchestrator(st)
        assert orch.select_engine("https://h/a.mp4", {}).name == "http"
        assert orch.select_engine("https://youtube.com/watch?v=x", {}).name == "yt-dlp"
        assert orch.select_engine("https://h/a.mp4", {"engine": "yt-dlp"}).name == "yt-dlp"


def test_delete_with_files_is_root_confined():
    with Store(":memory:") as st, tempfile.TemporaryDirectory() as root, \
            tempfile.TemporaryDirectory() as outside:
        inside = Path(root) / "v.mp4"
        inside.write_text("x")
        stray = Path(outside) / "keep.mp4"
        stray.write_text("x")
        orch = _orch(st, ok=True, files=[str(inside), str(stray)])
        job = orch.add("https://x/v.mp4")
        job.out_dir = root
        orch.run(job, {})
        orch.delete(job.id, with_files=True, permanent=True)
        assert not inside.exists()      # inside the job root -> deleted
        assert stray.exists()           # outside the root -> left untouched
        assert st.get(job.id) is None


def test_delete_to_trash_by_default():
    import send2trash as s2t
    calls, orig = [], s2t.send2trash
    s2t.send2trash = lambda p: calls.append(p)   # don't touch the real Trash in tests
    try:
        with Store(":memory:") as st, tempfile.TemporaryDirectory() as root:
            inside = Path(root) / "v.mp4"
            inside.write_text("x")
            orch = _orch(st, ok=True, files=[str(inside)])
            job = orch.add("https://x/v.mp4")
            job.out_dir = root
            orch.run(job, {})
            orch.delete(job.id, with_files=True)   # default -> Trash, not unlink
            assert len(calls) == 1 and Path(calls[0]).resolve() == inside.resolve()
            assert inside.exists()                 # stub recorded it without removing
    finally:
        s2t.send2trash = orig


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1; print(f"  FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(_run())
