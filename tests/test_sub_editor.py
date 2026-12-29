"""Web subtitle editor: list/read/save cues, path guard, burn existing."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

SRT = "1\n00:00:01,000 --> 00:00:02,000\nمرحبا\n"


def _setup(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    from tarjim.core.job import Job, JobState
    from tarjim.store import Store

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00")
    (tmp_path / "clip.ar.srt").write_text(SRT, encoding="utf-8")
    db = tmp_path / "t.db"
    with Store(db) as st:
        job = Job(url="https://x.com/v", out_dir=str(tmp_path),
                  files=[str(video), str(tmp_path / "clip.ar.srt")])
        job.state = JobState.COMPLETED
        st.save(job)
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=db),
                   base_url="http://127.0.0.1:8770")
    return c, job.id, tmp_path / "clip.ar.srt", server


H = {"X-Tarjim-Token": "t"}


def test_list_read_and_save_cues(tmp_path):
    c, jid, srt, _ = _setup(tmp_path)
    assert c.get(f"/api/jobs/{jid}/subs", headers=H).json()["subs"] == \
        [{"name": "clip.ar.srt", "lang": "ar"}]
    cues = c.get(f"/api/jobs/{jid}/subs/clip.ar.srt", headers=H).json()["cues"]
    assert cues[0]["text"] == "مرحبا"
    cues[0]["text"] = "مرحباً بك"
    r = c.put(f"/api/jobs/{jid}/subs/clip.ar.srt", json={"cues": cues}, headers=H)
    assert r.json() == {"ok": True, "count": 1}
    assert "مرحباً بك" in srt.read_text(encoding="utf-8")


def test_unknown_subtitle_is_rejected(tmp_path):
    c, jid, _, _ = _setup(tmp_path)
    assert c.get(f"/api/jobs/{jid}/subs/evil.srt", headers=H).status_code == 404


def test_burn_existing_uses_the_chosen_language(tmp_path, monkeypatch):
    c, jid, _, server = _setup(tmp_path)
    (tmp_path / "clip.burned.mp4").write_bytes(b"\x00")
    called: dict = {}
    monkeypatch.setattr(server.Orchestrator, "reburn",
                        lambda self, files, opts, on_progress=None, cancel=None: called.update(opts=opts)
                        or str(tmp_path / "clip.burned.mp4"))
    monkeypatch.setattr(server.threading, "Thread",             # run the burn inline
                        lambda target, daemon: types.SimpleNamespace(start=target))
    r = c.post(f"/api/jobs/{jid}/burn", json={"burn_lang": "ar"}, headers=H)
    assert r.json()["burning"] is True
    assert called["opts"]["burn"] is True and called["opts"]["burn_lang"] == "ar"


def test_reburn_keeps_job_limits_and_never_revives_a_removed_job(tmp_path, monkeypatch):
    from tarjim.store import Store

    c, jid, _, server = _setup(tmp_path)
    db = tmp_path / "t.db"
    with Store(db) as st:
        j = st.get(jid)
        j.opts = {"max_size": 25, "crf": 22}
        st.save(j)
    called: dict = {}

    def fake_reburn(self, files, opts, on_progress=None, cancel=None):
        called.update(opts=opts)
        with Store(db) as st:          # the user removes the job while it burns
            st.delete(jid)
        return str(tmp_path / "clip.burned.mp4")

    monkeypatch.setattr(server.Orchestrator, "reburn", fake_reburn)
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    c.post(f"/api/jobs/{jid}/burn", json={"burn_lang": "ar"}, headers=H)
    assert called["opts"]["max_size"] == 25 and called["opts"]["crf"] == 22
    with Store(db) as st:
        assert st.get(jid) is None


def test_malformed_json_is_a_400_and_keeps_the_subtitle(tmp_path):
    c, jid, srt = _json_client(tmp_path)
    h = {"X-Tarjim-Token": "t"}
    before = srt.read_bytes()
    subs = f"/api/jobs/{jid}/subs/{srt.name}"
    for method, path in (("POST", "/api/jobs"), ("POST", "/api/stylecard"), ("PUT", subs),
                         ("POST", f"/api/jobs/{jid}/burn")):
        for body in (b"{bad", b"\xff\xfe", b"[]", b"null"):
            assert c.request(method, path, headers=h, content=body).status_code == 400, (path, body)
    for body in ({}, {"cues": [{"start": 1}]}, {"cues": [{"start": "x", "end": 2}]}, {"cues": 5}, {"cues": ["a"]}):
        assert c.put(subs, headers=h, json=body).status_code == 400, body
    assert srt.read_bytes() == before


def _json_client(tmp_path):
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    from tarjim.core.job import Job, JobState
    from tarjim.store import Store
    video, srt = tmp_path / "v.mp4", tmp_path / "v.ar.srt"
    video.write_bytes(b"x")
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nمرحبا\n", encoding="utf-8")
    with Store(tmp_path / "t.db") as st:
        job = st.save(Job(url="https://e.com/v", state=JobState.COMPLETED, out_dir=str(tmp_path),
                          files=[str(video), str(srt)]))
    app = server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db")
    return TestClient(app, base_url="http://127.0.0.1:8770"), job.id, srt
