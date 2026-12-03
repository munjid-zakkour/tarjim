"""Torrent engine argument-building + orchestrator routing (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.torrent import TorrentEngine  # noqa: E402
from tarjim.security import UnsafeURL  # noqa: E402
from tarjim.store import Store  # noqa: E402

ENG = TorrentEngine()
MAGNET = "magnet:?xt=urn:btih:abc123"
TORRENT_URL = "https://example.org/x.torrent"


def test_build_magnet_has_dir_and_url_last():
    argv, _ = ENG._build(MAGNET, "/tmp/out", {})
    assert argv[0] == "aria2c" and "--seed-time=0" in argv
    assert argv[argv.index("-d") + 1] == "/tmp/out"
    assert argv[-2] == "--" and argv[-1] == MAGNET


def test_build_accepts_torrent_url():
    argv, _ = ENG._build(TORRENT_URL, "/tmp/out", {})
    assert argv[-1] == TORRENT_URL


def test_build_rejects_leading_dash():
    with pytest.raises(UnsafeURL):
        ENG._build("-x--seed-time=9999", "/tmp/out", {})


def test_proxy_redacted():
    argv, redacted = ENG._build(MAGNET, "/tmp/out", {"proxy": "http://p:8080"})
    assert "http://p:8080" in argv and "http://p:8080" not in redacted
    assert "***" in redacted


def test_orchestrator_routes_torrents(tmp_path):
    orch = Orchestrator(Store(str(tmp_path / "d.db")), out_dir=str(tmp_path))
    assert orch.select_engine(MAGNET, {}).name == "torrent"
    assert orch.select_engine(TORRENT_URL, {}).name == "torrent"
    assert orch.select_engine("https://x.com/v", {}).name == "yt-dlp"


def test_add_accepts_magnet(tmp_path):
    orch = Orchestrator(Store(str(tmp_path / "d.db")), out_dir=str(tmp_path))
    job = orch.add(MAGNET)                 # magnet must not be rejected by guard_url
    assert job.engine == "torrent"
