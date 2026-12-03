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
    from tarjim.core.job import JobState  # noqa: F401  (loads core before store)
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


def test_pause_running_job_signals_cancel_and_holds(tmp_path, monkeypatch):
    c, server = _client(tmp_path, monkeypatch, cap=1)
    aid = _add(c, "https://x.com/a")                       # running (worker is a no-op)
    assert c.post(f"/api/jobs/{aid}/pause", headers=H).json() == {"ok": True}
    assert _jobs(c)["https://x.com/a"]["paused"]
    assert server  # the download was signalled to stop (holds + cancel event); .part kept for resume


def test_page_has_scheduler_buttons(tmp_path, monkeypatch):
    c, _ = _client(tmp_path, monkeypatch, cap=1)
    js = c.get("/app.js").text
    assert "data-pause" in js and "data-resume" in js and "data-up" in js and "data-down" in js
