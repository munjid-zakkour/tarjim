"""Web UI: favicon served, and the options panel maps to engine opts."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402


def _client(tmp_path, monkeypatch, seen):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    db = tmp_path / "t.db"   # created lazily on first Store open
    monkeypatch.setattr(server.Orchestrator, "run",
                        lambda self, job, opts, **kw: seen.update(opts=opts))
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    return TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=db),
                      base_url="http://127.0.0.1:8770")


def test_favicon_served(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, {})
    r = c.get("/favicon.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in r.text
    assert '<link rel="icon"' in c.get("/").text


def test_options_map_to_opts(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    h = {"X-Tarjim-Token": "t"}
    c.post("/api/jobs", json={"url": "https://x.com/v", "dual_burn": True,
                              "embed_subs": True, "thumbnail": True,
                              "max_height": 1080, "audio": True}, headers=h)
    o = seen["opts"]
    assert o["dual_burn"] == "ar+en" and o["burn"] is True   # dual implies burn
    assert o["embed_subs"] is True and o["subtitles"] is True
    assert o["thumbnail"] is True and o["max_height"] == 1080 and o["audio_only"] is True


def test_plain_burn_without_dual(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    c.post("/api/jobs", json={"url": "https://x.com/v", "burn": True},
           headers={"X-Tarjim-Token": "t"})
    assert seen["opts"]["burn"] is True and "dual_burn" not in seen["opts"]
