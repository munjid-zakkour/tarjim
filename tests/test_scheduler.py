"""Concurrency-capped scheduler: queue, pause/resume, reorder."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

H = {"X-Tarjim-Token": "t"}


def _client(tmp_path, monkeypatch, cap=1):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    # workers never actually run, so a "started" job just occupies a slot:
    # that lets us watch what queues behind the concurrency cap.
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=lambda: None))
    db = tmp_path / "t.db"
    from tarjim.store import Store
    with Store(db) as st:
        st.set_setting("max_concurrent", str(cap))
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=db),
                   base_url="http://127.0.0.1:8770")
    return c, server


def _add(c, u):
    return c.post("/api/jobs", json={"url": u}, headers=H).json()["id"]


def _jobs(c):
    return {j["url"]: j for j in c.get("/api/jobs", headers=H).json()["jobs"]}


def test_cap_queues_the_rest(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    _add(c, "https://x.com/a"); _add(c, "https://x.com/b"); _add(c, "https://x.com/c")
    js = _jobs(c)
    assert not js["https://x.com/a"]["waiting"]            # first one is running
    assert js["https://x.com/b"]["waiting"] and js["https://x.com/b"]["pos"] == 1
    assert js["https://x.com/c"]["waiting"] and js["https://x.com/c"]["pos"] == 2


def test_reorder_moves_a_waiting_job_up(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    _add(c, "https://x.com/a"); _add(c, "https://x.com/b")
    cid = _add(c, "https://x.com/c")                       # b=pos1, c=pos2
    assert c.post(f"/api/jobs/{cid}/move", json={"dir": "up"}, headers=H).json() == {"ok": True}
    js = _jobs(c)
    assert js["https://x.com/c"]["pos"] == 1 and js["https://x.com/b"]["pos"] == 2


def test_pause_and_resume_a_queued_job(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    _add(c, "https://x.com/a")
    bid = _add(c, "https://x.com/b")                       # waiting
    assert c.post(f"/api/jobs/{bid}/pause", headers=H).json() == {"ok": True}
    jb = _jobs(c)["https://x.com/b"]
    assert jb["paused"] and not jb["waiting"]              # held: no longer in the queue line
    c.post(f"/api/jobs/{bid}/resume", headers=H)
    assert _jobs(c)["https://x.com/b"]["waiting"]          # back in line


def test_resume_only_what_pause_held(tmp_path, monkeypatch):
    """Resuming an unknown or never-paused job is refused: it must not take a slot."""
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    for jid in ("nope", "../x"):
        assert c.post(f"/api/jobs/{jid}/resume", headers=H).status_code in (404, 409)
    aid = _add(c, "https://x.com/a")                       # running
    assert c.post(f"/api/jobs/{aid}/resume", headers=H).status_code == 409
    bid = _add(c, "https://x.com/b")
    assert _jobs(c)["https://x.com/b"]["pos"] == 1         # the slot is still a's, b waits first
    assert bid


def test_pause_then_resume_a_running_job_finishes_it(tmp_path, monkeypatch):
    """Real worker threads: pausing stops the download (held as queued), and resuming
    runs it again to completion: the pause's stop signal must not cancel the new run."""
    pytest.importorskip("fastapi")
    import time

    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    from tarjim.core.job import JobState

    started = []

    def fake_run(self, job, opts, on_progress=None, cancel=None):
        started.append(cancel.is_set())
        for s in (JobState.PROBING, JobState.READY, JobState.DOWNLOADING):
            job.transition(s)
        self.store.save(job)
        for _ in range(100):                     # "downloading" until stopped (or 2 s)
            if cancel.is_set():
                job.transition(JobState.CANCELED)
                break
            time.sleep(0.02)
        else:
            job.transition(JobState.POSTPROCESSING)
            job.transition(JobState.COMPLETED)
        self.store.save(job)
        return job

    monkeypatch.setattr(server.Orchestrator, "run", fake_run)
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db"),
                   base_url="http://127.0.0.1:8770")

    def wait(pred):
        for _ in range(250):
            if pred(_jobs(c)["https://x.com/a"]):
                return True
            time.sleep(0.02)
        return False

    _add(c, "https://x.com/a")
    aid = c.get("/api/jobs", headers=H).json()["jobs"][0]["id"]
    assert wait(lambda j: j["state"] == "downloading")
    c.post(f"/api/jobs/{aid}/pause", headers=H)
    assert wait(lambda j: j["state"] == "queued" and j["paused"])   # held, not canceled
    c.post(f"/api/jobs/{aid}/resume", headers=H)
    assert wait(lambda j: j["state"] == "completed")
    assert started == [False, False]          # the resumed run starts with a clear signal


def test_page_has_scheduler_buttons(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    js = c.get("/app.js").text
    assert "data-pause" in js and "data-resume" in js and "data-up" in js and "data-down" in js


def test_big_batch_does_not_block_other_requests(tmp_path, monkeypatch):
    """Queueing a long list writes to the database once per item: other requests (the
    page's own polling, the live updates) must still be answered meanwhile."""
    pytest.importorskip("fastapi")
    import threading
    import time

    from fastapi.testclient import TestClient

    import tarjim.api.server as server

    real_add = server.Orchestrator.add

    def slow_add(self, url, **kw):
        time.sleep(0.05)                                    # a slow disk, 20 items -> ~1 s
        return real_add(self, url, **kw)

    monkeypatch.setattr(server.Orchestrator, "add", slow_add)
    monkeypatch.setattr(server.Orchestrator, "run", lambda self, job, opts, **kw: job)  # no download
    app = server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db")
    text = "\n".join(f"https://x.com/{i}" for i in range(20))
    with TestClient(app, base_url="http://127.0.0.1:8770") as c:
        done = {}
        t = threading.Thread(target=lambda: done.update(r=c.post(
            "/api/jobs", json={"kind": "batch", "text": text}, headers=H).json()))
        t.start()
        time.sleep(0.2)                                     # the batch is being queued now
        t0 = time.monotonic()
        assert c.get("/api/fonts", headers=H).status_code == 200
        waited = time.monotonic() - t0
        t.join()
    assert done["r"]["queued"] == 20
    assert waited < 0.5, f"a request waited {waited:.2f}s behind the batch"


def test_removing_a_running_job_does_not_bring_it_back(tmp_path, monkeypatch):
    """Real worker and orchestrator: the run's last saves must not re-create the row."""
    pytest.importorskip("fastapi")
    import threading

    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    from tarjim.engines.base import EngineResult
    from tarjim.engines.ytdlp import YtDlpEngine
    started, removed = threading.Event(), threading.Event()

    def slow(self, url, out_dir, opts, on_progress=None, cancel=None):
        started.set()
        assert cancel.wait(10) and removed.wait(10)    # yt-dlp takes a moment to stop
        return EngineResult(ok=False, error="canceled")

    monkeypatch.setattr(YtDlpEngine, "download", slow)
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db"),
                   base_url="http://127.0.0.1:8770")
    before = set(threading.enumerate())
    jid = c.post("/api/jobs", headers=H, json={"url": "https://x.com/a"}).json()["id"]
    assert started.wait(10)
    assert c.post(f"/api/jobs/{jid}/remove", headers=H).json() == {"ok": True}
    removed.set()
    for t in set(threading.enumerate()) - before:      # let the worker save its last state
        t.join(5)
    assert _jobs(c) == {}
