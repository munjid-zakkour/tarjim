"""Web queue actions: retry (re-run with remembered opts), remove, clear finished."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

H = {"X-Tarjim-Token": "t"}


def _client(tmp_path, monkeypatch, seen):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    # run() is a no-op here; record the opts each spawned job runs with
    monkeypatch.setattr(server.Orchestrator, "run",
                        lambda self, job, opts, **kw: seen.setdefault("opts", []).append(opts))
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db"),
                   base_url="http://127.0.0.1:8770")
    return c, server


def _mark(tmp_path, job_id, state):
    """Force a stored job into a terminal state (bypassing the state machine)."""
    from tarjim.core.job import JobState  # imported first -> avoids the store-first circular import
    from tarjim.store import Store
    with Store(tmp_path / "t.db") as st:
        j = st.get(job_id)
        j.state = JobState(state)
        st.save(j)


def test_remove_deletes_a_job(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, {})
    jid = c.post("/api/jobs", json={"url": "https://x.com/v"}, headers=H).json()["id"]
    assert c.post(f"/api/jobs/{jid}/remove", headers=H).json() == {"ok": True}
    assert c.get("/api/jobs", headers=H).json()["jobs"] == []


def test_retry_reruns_with_remembered_opts(tmp_path, monkeypatch):
    seen: dict = {}
    c, _ = _client(tmp_path, monkeypatch, seen)
    jid = c.post("/api/jobs", json={"url": "https://x.com/v", "burn": True, "burn_lang": "ar"},
                 headers=H).json()["id"]
    _mark(tmp_path, jid, "failed")
    r = c.post(f"/api/jobs/{jid}/retry", headers=H).json()
    assert r["id"] != jid                       # old card replaced by a fresh run
    assert seen["opts"][-1]["burn"] is True and seen["opts"][-1]["burn_lang"] == "ar"
    ids = [j["id"] for j in c.get("/api/jobs", headers=H).json()["jobs"]]
    assert jid not in ids and r["id"] in ids



def test_restart_fails_orphans_and_retry_keeps_their_opts(tmp_path, monkeypatch):
    """A job left "downloading" by a closed server becomes failed on the next start,
    and Retry re-runs it with its stored opts (the in-memory ones are gone)."""
    from tarjim.core.job import Job, JobState
    from tarjim.store import Store
    with Store(tmp_path / "t.db") as st:
        old = st.save(Job(url="https://x.com/v", state=JobState.DOWNLOADING, pid=0, updated_at=1.0,
                          opts={"burn": True, "burn_lang": "ar"}))
    seen: dict = {}
    c, _ = _client(tmp_path, monkeypatch, seen)          # the "restarted" server
    job = next(j for j in c.get("/api/jobs", headers=H).json()["jobs"] if j["id"] == old.id)
    assert job["state"] == "failed" and "interrupted" in job["error"]
    c.post(f"/api/jobs/{old.id}/retry", headers=H)
    assert seen["opts"][-1]["burn"] is True and seen["opts"][-1]["burn_lang"] == "ar"

def test_retry_rejects_a_running_job(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, {})
    jid = c.post("/api/jobs", json={"url": "https://x.com/v"}, headers=H).json()["id"]
    assert c.post(f"/api/jobs/{jid}/retry", headers=H).status_code == 409


def test_clear_removes_only_finished(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, {})
    done = c.post("/api/jobs", json={"url": "https://x.com/a"}, headers=H).json()["id"]
    run = c.post("/api/jobs", json={"url": "https://x.com/b"}, headers=H).json()["id"]
    _mark(tmp_path, done, "completed")          # `run` stays in its default (non-terminal) state
    assert c.post("/api/jobs/clear", headers=H).json() == {"ok": True, "removed": 1}
    ids = [j["id"] for j in c.get("/api/jobs", headers=H).json()["jobs"]]
    assert ids == [run]


def test_page_has_queue_buttons(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, {})
    js = c.get("/app.js").text
    assert "data-retry" in js and "data-rm" in js and "clearfin" in js
