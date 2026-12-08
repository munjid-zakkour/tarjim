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


def _dead_pid() -> int:
    import subprocess
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_owner_alive():
    from tarjim.core.job import owner_alive
    assert owner_alive(os.getpid())
    from tarjim.core.job import RUN_ID
    assert owner_alive(os.getpid(), RUN_ID) and not owner_alive(os.getpid(), "old-run")
    assert not owner_alive(0) and not owner_alive(_dead_pid())


def test_fail_orphans_only_touches_dead_owners():
    """A run that was closed/crashed mid-download leaves the job "downloading" forever;
    a job another live process is running must be left alone."""
    from tarjim.core.job import RUN_ID

    with Store(":memory:") as st:
        orphan = Job(url="https://x/a", state=S.DOWNLOADING, pid=_dead_pid(), progress=40)
        unowned = Job(url="https://x/b", state=S.QUEUED, updated_at=1.0)   # pid 0, long quiet
        recent = Job(url="https://x/e", state=S.DOWNLOADING)        # pid 0, just changed:
                                                                    # an older Tarjim may run it
        live = Job(url="https://x/c", state=S.POSTPROCESSING, pid=os.getpid(), run=RUN_ID)
        # a restarted container: same pid (often 1), but the job is from the previous run
        reused = Job(url="https://x/f", state=S.DOWNLOADING, pid=os.getpid(), run="old-run")
        done = Job(url="https://x/d", state=S.COMPLETED, pid=_dead_pid())
        for j in (orphan, unowned, live, done, recent, reused):
            st.save(j)
        assert st.fail_orphans() == 3
        assert st.get(reused.id).state is S.FAILED
        assert st.get(orphan.id).state is S.FAILED and "Retry" in st.get(orphan.id).error
        assert st.get(unowned.id).state is S.FAILED
        assert st.get(recent.id).state is S.DOWNLOADING
        assert st.get(live.id).state is S.POSTPROCESSING
        assert st.get(done.id).state is S.COMPLETED


def test_old_database_gets_the_pid_column(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    with Store(db) as st:
        st.save(Job(url="https://x/y"))
    con = sqlite3.connect(db)
    con.execute("ALTER TABLE jobs DROP COLUMN pid")
    con.commit()
    con.close()
    with Store(db) as st:                      # reopening migrates it
        assert st.list()[0].pid == 0 and st.list()[0].run == ""
