"""SQLite store tests (standalone or pytest)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.job import Job  # noqa: E402
from tarjim.core.job import JobState as S
from tarjim.store import Store, app_data_dir, default_db_path  # noqa: E402


def test_save_get_roundtrip():
    with Store(":memory:") as st:
        j = Job(url="https://x/y", kind="video", files=["v.mp4", "v.ar.srt"])
        j.format_sel = "bestvideo+bestaudio"
        st.save(j)
        got = st.get(j.id)
        assert got is not None
        assert got.url == j.url and got.files == ["v.mp4", "v.ar.srt"]
        assert got.state is S.QUEUED and got.format_sel == "bestvideo+bestaudio"


def test_upsert_updates():
    with Store(":memory:") as st:
        j = Job(url="u")
        st.save(j)
        j.transition(S.PROBING).transition(S.READY)
        st.save(j)
        assert len(st.list()) == 1          # same id, updated not duplicated
        assert st.get(j.id).state is S.READY


def test_list_and_filter():
    with Store(":memory:") as st:
        a = Job(url="a"); b = Job(url="b"); c = Job(url="c")
        b.transition(S.PROBING).transition(S.READY).transition(S.DOWNLOADING).transition(S.POSTPROCESSING).transition(S.COMPLETED)
        c.transition(S.CANCELED)
        for j in (a, b, c):
            st.save(j)
        assert len(st.list()) == 3
        assert {j.id for j in st.list(states=[S.COMPLETED])} == {b.id}
        assert {j.id for j in st.list(states=["queued"])} == {a.id}


def test_resumable_excludes_terminal():
    with Store(":memory:") as st:
        active = Job(url="a")
        active.transition(S.PROBING).transition(S.READY).transition(S.DOWNLOADING).transition(S.PAUSED)
        done = Job(url="b")
        for s in (S.PROBING, S.READY, S.DOWNLOADING, S.POSTPROCESSING, S.COMPLETED):
            done.transition(s)
        st.save(active); st.save(done)
        ids = {j.id for j in st.resumable()}
        assert active.id in ids and done.id not in ids


def test_delete():
    with Store(":memory:") as st:
        j = Job(url="u"); st.save(j)
        assert st.delete(j.id) is True
        assert st.get(j.id) is None
        assert st.delete("nope") is False


def test_settings_and_archive():
    with Store(":memory:") as st:
        st.set_setting("theme", "dark")
        assert st.get_setting("theme") == "dark"
        st.set_setting("theme", "light")
        assert st.get_setting("theme") == "light"
        assert st.get_setting("missing", "def") == "def"
        st.archive_add("yt:ABC", source="youtube")
        assert st.archive_has("yt:ABC") and not st.archive_has("yt:XYZ")


def test_file_backed_persists_across_connections():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.db"
        with Store(p) as st:
            j = Job(url="u"); st.save(j)
        with Store(p) as st2:              # reopen -> state survived
            assert st2.get(j.id) is not None


def test_app_data_dir_is_path():
    assert app_data_dir().name == "tarjim"
    assert str(default_db_path()).endswith("tarjim.db")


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
