"""Job cards: the video's title (from yt-dlp's own --print line) and a thumbnail copy
served from the app's data folder, so the page's CSP can stay img-src 'self'."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines import ytdlp as ymod  # noqa: E402
from tarjim.engines.base import EngineResult, ProgressEvent  # noqa: E402
from tarjim.store import Store  # noqa: E402

H = {"X-Tarjim-Token": "t"}


def test_build_prints_title_and_copies_thumb_outside_out_dir():
    argv, _ = ymod.YtDlpEngine()._build("https://e.com/v", "/tmp/out", {"_thumb": "/data/thumbs/abc"})
    assert "before_dl:TARJIM-TITLE %(title)s" in argv and "--no-quiet" in argv
    assert "--write-thumbnail" in argv
    from pathlib import Path
    assert f"thumbnail:{Path('/data/thumbs')}" in argv and "thumbnail:abc.%(ext)s" in argv
    plain, _ = ymod.YtDlpEngine()._build("https://e.com/v", "/tmp/out", {})
    assert "--write-thumbnail" not in plain     # no copy unless the caller asks for one


def test_engine_reports_title_and_keeps_it_out_of_files(monkeypatch, tmp_path):
    lines = ["TARJIM-TITLE كيف يعمل الجهاز المناعي؟", "[download]  50.0% of 10MiB at 1.0MiB/s ETA 00:05"]
    monkeypatch.setattr(ymod.YtDlpEngine, "available", lambda self: True)
    monkeypatch.setattr(ymod, "run_lines", lambda argv, cancel, on_line: ([on_line(x) for x in lines], (0, []))[1])
    seen = []
    res = ymod.YtDlpEngine().download("https://e.com/v", str(tmp_path), {}, on_progress=seen.append)
    assert res.ok and res.files == []
    assert seen[0].title == "كيف يعمل الجهاز المناعي؟" and seen[1].percent == 50.0


def test_orchestrator_keeps_the_title_and_passes_the_thumb_path(tmp_path):
    got = {}

    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            got["thumb"] = opts.get("_thumb")
            on_progress(ProgressEvent(stage="downloading", title="Talk"))
            return EngineResult(ok=True, files=[])

    with Store(tmp_path / "t.db") as st:
        orch = Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng(),
                            thumbs_dir=str(tmp_path / "thumbs"))
        job = orch.add("https://e.com/v")
        orch.run(job, {})
        assert st.get(job.id).title == "Talk"
        assert "_thumb" not in st.get(job.id).opts      # private: never stored
    assert got["thumb"] == str(tmp_path / "thumbs" / job.id)


def _client(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    monkeypatch.setattr(server.Orchestrator, "run", lambda self, job, opts, **kw: None)
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db"),
                   base_url="http://127.0.0.1:8770")
    return c


def test_thumb_endpoint_flag_and_cleanup(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    jid = c.post("/api/jobs", headers=H, json={"url": "https://e.com/v"}).json()["id"]
    assert c.get(f"/api/jobs/{jid}/thumb", headers=H).status_code == 404
    assert not c.get("/api/jobs", headers=H).json()["jobs"][0]["thumb"]

    (tmp_path / "thumbs").mkdir()
    (tmp_path / "thumbs" / f"{jid}.webp").write_bytes(b"RIFF....WEBP")
    assert c.get("/api/jobs", headers=H).json()["jobs"][0]["thumb"] is True
    r = c.get(f"/api/jobs/{jid}/thumb?token=t")          # how the page's <img> asks
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert c.get(f"/api/jobs/{jid}/thumb").status_code == 401
    assert c.get("/api/jobs/..%2Fx/thumb", headers=H).status_code == 404

    c.post(f"/api/jobs/{jid}/remove", headers=H)
    assert not (tmp_path / "thumbs" / f"{jid}.webp").exists()   # the card's picture goes with it


def test_old_database_gains_the_title_column(tmp_path):
    import sqlite3

    from tarjim.core.job import Job
    db = tmp_path / "old.db"
    with Store(db) as st:
        st.save(Job(url="https://e.com/v", id="a"))
    con = sqlite3.connect(db)
    con.execute("ALTER TABLE jobs DROP COLUMN title")    # as written by an older Tarjim
    con.commit()
    con.close()
    with Store(db) as st:
        assert st.get("a").title == ""
        j = st.get("a")
        j.title = "عنوان"
        st.save(j)
        assert st.get("a").title == "عنوان"
