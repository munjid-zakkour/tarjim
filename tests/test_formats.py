"""Quality probe: parse yt-dlp -J into distinct video heights; web + CLI paths."""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

_INFO = {"formats": [
    {"height": 1080, "vcodec": "avc1"},
    {"height": 720, "vcodec": "avc1"},
    {"height": 720, "vcodec": "vp9"},          # duplicate height
    {"height": None, "vcodec": "none", "acodec": "mp4a"},  # audio only
    {"vcodec": "avc1"},                         # no height
]}


def _fake_run(stdout):
    return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout, "")


def test_ytdlp_formats_distinct_sorted(monkeypatch):
    from tarjim.core import subscriptions as sub
    monkeypatch.setattr(sub.subprocess, "run", _fake_run(json.dumps(_INFO)))
    assert sub.ytdlp_formats("https://x.com/v") == [1080, 720]


def test_ytdlp_formats_bad_json_is_empty(monkeypatch):
    from tarjim.core import subscriptions as sub
    monkeypatch.setattr(sub.subprocess, "run", _fake_run("not json"))
    assert sub.ytdlp_formats("https://x.com/v") == []


def test_web_formats_endpoint(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    monkeypatch.setattr(server, "ytdlp_formats", lambda url: [2160, 1080])
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db"),
                   base_url="http://127.0.0.1:8770")
    r = c.get("/api/formats?url=https://x.com/v", headers={"X-Tarjim-Token": "t"})
    assert r.json() == {"heights": [2160, 1080]}
    assert 'id="probe"' in c.get("/").text


def test_cli_formats(monkeypatch):
    from typer.testing import CliRunner

    from tarjim import cli
    monkeypatch.setattr("tarjim.core.subscriptions.ytdlp_formats", lambda url: [1080, 480])
    out = CliRunner().invoke(cli.app, ["formats", "https://x.com/v"]).output
    assert "1080p" in out and "480p" in out
