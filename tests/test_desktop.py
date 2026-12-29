"""Desktop installers: launcher routing, bundled-tool PATH order, yt-dlp self-update,
the Quit endpoint, and the build script's checksum/asset helpers."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
import time
from pathlib import Path

import pytest

from tarjim import desktop

_ROOT = Path(__file__).resolve().parent.parent


def _bundle(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    for t in ("ffmpeg", "yt-dlp"):
        (b / f"{t}{desktop._EXE}").write_text("#!/bin/sh\n")
    return b


def test_path_order_user_tools_win_bundled_is_fallback(tmp_path, monkeypatch):
    b, own = _bundle(tmp_path), tmp_path / "own"
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.delenv("TARJIM_PREFER_BUNDLED", raising=False)
    monkeypatch.setattr(desktop.shutil, "which", lambda name: None)        # no system yt-dlp
    desktop.setup_path(b, own)
    parts = os.environ["PATH"].split(os.pathsep)
    assert parts == [str(own), "/usr/bin", str(b)] and (own / f"yt-dlp{desktop._EXE}").is_file()

    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setattr(desktop.shutil, "which", lambda name: "/usr/bin/yt-dlp")  # user has one
    desktop.setup_path(b, tmp_path / "own2")
    assert os.environ["PATH"].split(os.pathsep) == ["/usr/bin", str(b)]
    assert not (tmp_path / "own2").exists()

    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("TARJIM_PREFER_BUNDLED", "1")
    desktop.setup_path(b, own)
    assert os.environ["PATH"].split(os.pathsep)[0] == str(b)


def test_not_frozen_leaves_path_alone(monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin")
    desktop.setup_path()                       # no sys._MEIPASS in tests
    assert os.environ["PATH"] == "/usr/bin"


class _Settings(dict):
    def get_setting(self, k, d=None):
        return self.get(k, d)

    def set_setting(self, k, v):
        self[k] = v


def test_ytdlp_updates_once_a_day_and_can_be_turned_off(tmp_path, monkeypatch):
    own = tmp_path
    (own / f"yt-dlp{desktop._EXE}").write_text("x")
    calls = []
    monkeypatch.setattr(desktop.subprocess, "run", lambda cmd, **k: calls.append(cmd))
    st = _Settings()
    assert desktop.update_ytdlp(own, st) and calls[-1][1:] == ["-U"]
    assert not desktop.update_ytdlp(own, st)                       # checked < 24 h ago
    st["ytdlp_checked"] = str(time.time() - 2 * 24 * 3600)
    st["ytdlp_autoupdate"] = "off"
    assert not desktop.update_ytdlp(own, st) and len(calls) == 1


def test_launcher_routes(monkeypatch, tmp_path):
    import tarjim.cli as cli
    seen = []
    monkeypatch.setattr(cli, "main", lambda: seen.append(list(sys.argv[1:])))
    monkeypatch.setattr(desktop, "setup_path", lambda: None)
    monkeypatch.setattr(desktop.Path, "home", lambda: tmp_path)
    opened = []
    monkeypatch.setattr(desktop.webbrowser, "open", opened.append)

    monkeypatch.setattr(sys, "argv", ["Tarjim", "-psn_0_123", "get", "https://e.com/v"])
    desktop.main()                                                   # CLI use
    monkeypatch.setattr(desktop, "running", lambda port=8765: True)
    monkeypatch.setattr(sys, "argv", ["Tarjim", "-psn_0_1"])
    token_file = tmp_path / "web-8765.token"
    monkeypatch.setattr("tarjim.store.web_token_file", lambda port: token_file)
    desktop.main()                                                   # 2nd double-click
    token_file.write_text("abc")
    monkeypatch.setattr(sys, "argv", ["Tarjim"])
    desktop.main()                                                   # the usual one: signed in
    monkeypatch.setattr(desktop, "running", lambda port=8765: False)
    monkeypatch.setattr(sys, "argv", ["Tarjim"])
    desktop.main()                                                   # 1st double-click
    assert seen == [["get", "https://e.com/v"], ["web", "-o", str(tmp_path / "Downloads" / "Tarjim")]]
    assert opened == ["http://127.0.0.1:8765/", "http://127.0.0.1:8765/?token=abc"] and (tmp_path / "Downloads" / "Tarjim").is_dir()


def test_frozen_app_writes_utf8_to_a_cp1252_pipe(monkeypatch):
    import io
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", newline="\n")   # a Windows pipe
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", out)
    desktop._setup_stdio()
    print("✓ مرحباً", file=out)                                    # raised UnicodeEncodeError
    out.flush()
    assert out.buffer.getvalue().decode("utf-8") == "✓ مرحباً\n"


def test_quit_endpoint(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    app = server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db")
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    h = {"X-Tarjim-Token": "t"}
    assert c.post("/api/quit", headers=h).status_code == 404          # not run by `tarjim web`
    stopped = []
    app.state.request_stop = lambda: stopped.append(True)
    assert c.post("/api/quit").status_code == 401
    assert c.post("/api/quit", headers=h).json() == {"ok": True} and stopped == [True]
    assert 'id="quit"' in c.get("/?token=t").text


def _build_module():
    spec = importlib.util.spec_from_file_location("tarjim_build", _ROOT / "packaging" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_build_helpers_verify_checksums_and_pick_stable_ffmpeg():
    b = _build_module()
    data = b"tool"
    sums = f"{hashlib.sha256(data).hexdigest()}  yt-dlp_macos\nabc  ./other\n"
    b.verify(data, b.sums_lookup(sums, "yt-dlp_macos"), "yt-dlp_macos")
    with pytest.raises(SystemExit, match="mismatch"):
        b.verify(b"evil", b.sums_lookup(sums, "yt-dlp_macos"), "yt-dlp_macos")
    with pytest.raises(SystemExit, match="not listed"):
        b.sums_lookup(sums, "yt-dlp.exe")
    assets = {n: "u" for n in (
        "ffmpeg-N-129650-g2b5f17425f-win64-gpl.zip", "ffmpeg-n8.1.4-6-gb017be31ff-win64-gpl-8.1.zip",
        "ffmpeg-n9.1-15-gf808c539ae-win64-gpl-9.1.zip", "ffmpeg-n9.1-15-gf808c539ae-win64-gpl-shared-9.1.zip",
        "ffmpeg-n10.0-1-gabc-linux64-gpl-10.0.tar.xz")}
    assert b.best_btbn(assets, "win64") == "ffmpeg-n9.1-15-gf808c539ae-win64-gpl-9.1.zip"
    assert b.best_btbn(assets, "linux64") == "ffmpeg-n10.0-1-gabc-linux64-gpl-10.0.tar.xz"


def test_packaging_files_exist():
    for f in ("entry.py", "icon.icns", "icon.ico", "THIRD_PARTY.md", "windows/tarjim.iss"):
        assert (_ROOT / "packaging" / f).is_file(), f
