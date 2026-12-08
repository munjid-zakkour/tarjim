"""Deterministic coverage of engine download() paths — no real network/tools.

Subprocess engines are driven by tiny fake binaries that write into $FAKE_OUT;
the HTTP engine is driven by a localhost server serving fixed bytes.
"""
from __future__ import annotations

import functools
import http.server
import os
import socketserver
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.engines.gallerydl import GalleryDlEngine  # noqa: E402
from tarjim.engines.http import HttpEngine  # noqa: E402
from tarjim.engines.torrent import TorrentEngine  # noqa: E402
from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402

MISSING = "tarjim-no-such-binary-xyz"


def _fake(tmp_path, name: str, body: str) -> str:
    if sys.platform == "win32":  # POSIX /bin/sh shims aren't executable on Windows
        pytest.skip("fake /bin/sh binaries are POSIX-only")
    p = tmp_path / name
    p.write_text("#!/bin/sh\n" + body)
    p.chmod(0o755)
    return str(p)


# ---- subprocess engines: happy paths ----------------------------------------

def test_ytdlp_download_happy(tmp_path, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setenv("FAKE_OUT", str(out))
    binary = _fake(tmp_path, "yt-dlp",
                   'f="$FAKE_OUT/video.mp4"; : > "$f"\n'
                   'printf "[download] Destination: %s\\n" "$f"\n'
                   'printf "[download]  50.0%% at 2.0MiB/s ETA 00:05\\n"\n')
    pct = []
    res = YtDlpEngine(binary=binary).download(
        "https://x.com/v", str(out), {}, on_progress=lambda e: pct.append(e.percent))
    assert res.ok
    assert res.files == [str(out / "video.mp4")]
    assert 50.0 in pct


def test_ytdlp_subtitle_failure_is_a_warning(tmp_path, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setenv("FAKE_OUT", str(out))
    binary = _fake(tmp_path, "yt-dlp",
                   'f="$FAKE_OUT/video.mp4"; : > "$f"\n'
                   'printf "WARNING: Unable to download video subtitles for \'ar-en\': HTTP Error 429\\n"\n'
                   'printf "[download] Destination: %s\\n" "$f"\n')
    res = YtDlpEngine(binary=binary).download("https://x.com/v", str(out), {"burn": True})
    assert res.ok and res.files == [str(out / "video.mp4")]
    assert "HTTP Error 429" in res.error and res.error.startswith("Unable to")


_ARIA_D = 'while [ $# -gt 0 ]; do [ "$1" = -d ] && D="$2"; shift; done\n'   # aria2c -d DIR


def test_torrent_download_happy(tmp_path, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setenv("FAKE_OUT", str(out))
    binary = _fake(tmp_path, "aria2c", _ARIA_D +
                   'printf "downloading (50%%)\\n"\n'
                   ': > "$D/movie.mkv"\n'
                   ': > "$D/movie.mkv.aria2"\n'
                   ': > "$FAKE_OUT/other-job.mp4"\n')     # another job finishing meanwhile
    pct = []
    res = TorrentEngine(binary=binary).download(
        "magnet:?xt=urn:btih:abc", str(out), {}, on_progress=lambda e: pct.append(e.percent))
    assert res.ok
    assert res.files == [str(out / "movie.mkv")]     # .aria2 file and other jobs' files excluded
    assert 50.0 in pct
    assert sorted(p.name for p in out.iterdir()) == ["movie.mkv", "other-job.mp4"]   # stage gone


def test_torrent_keeps_folder_layout_and_partial_files_for_retry(tmp_path):
    out = tmp_path / "out"
    ok = _fake(tmp_path, "aria2c", _ARIA_D + 'mkdir -p "$D/Show/S1"\n: > "$D/Show/S1/e1.mkv"\n')
    res = TorrentEngine(binary=ok).download("magnet:?xt=urn:btih:abc", str(out), {})
    assert res.files == [str(out / "Show" / "S1" / "e1.mkv")]
    bad = _fake(tmp_path, "aria2-bad", _ARIA_D + ': > "$D/half.mkv"\nexit 7\n')
    res = TorrentEngine(binary=bad).download("magnet:?xt=urn:btih:def", str(out), {})
    assert not res.ok and not res.files
    assert [p.name for p in out.glob(".tarjim-torrent-*/half.mkv")] == ["half.mkv"]   # resumable


def test_gallery_download_happy(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    binary = _fake(tmp_path, "gallery-dl",
                   f': > "{out}/img001.jpg"\n'
                   f'printf "%s\\n" "{out}/img001.jpg"\n')
    res = GalleryDlEngine(binary=binary).download("https://g.site/album", str(out), {})
    assert res.ok and res.files == [str(out / "img001.jpg")]


def test_gallery_download_nonzero_exit(tmp_path):
    binary = _fake(tmp_path, "gallery-dl", 'printf "boom\\n"\nexit 3\n')
    res = GalleryDlEngine(binary=binary).download("https://g.site/album", str(tmp_path / "o"), {})
    assert not res.ok and "boom" in res.error


def test_download_cancel_terminates(tmp_path, monkeypatch):
    import threading
    monkeypatch.setenv("FAKE_OUT", str(tmp_path))
    binary = _fake(tmp_path, "aria2c", 'printf "line (10%%)\\n"\nsleep 5\n')
    ev = threading.Event()
    ev.set()                                             # cancelled before the first line is read
    res = TorrentEngine(binary=binary).download("magnet:?xt=urn:btih:a", str(tmp_path), {}, cancel=ev)
    assert not res.ok and res.error == "canceled"


def test_cancel_also_stops_the_engines_children(tmp_path, monkeypatch):
    """yt-dlp/aria2c start ffmpeg etc.: a cancel must not leave those running."""
    import threading
    import time

    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("PIDFILE", str(pidfile))
    binary = _fake(tmp_path, "aria2c", 'sleep 30 &\necho $! > "$PIDFILE"\necho started\nwait\n')
    ev = threading.Event()
    ev.set()
    res = TorrentEngine(binary=binary).download("magnet:?xt=urn:btih:a", str(tmp_path), {}, cancel=ev)
    assert res.error == "canceled"
    child = int(pidfile.read_text())
    for _ in range(40):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(child, 9)
        raise AssertionError("the engine's child kept running after cancel")


# ---- subprocess engines: missing binary -------------------------------------

def test_subprocess_engines_report_missing(tmp_path):
    for eng, url in ((YtDlpEngine(binary=MISSING), "https://x/v"),
                     (GalleryDlEngine(binary=MISSING), "https://g/a"),
                     (TorrentEngine(binary=MISSING), "magnet:?xt=urn:btih:a")):
        res = eng.download(url, str(tmp_path), {})
        assert not res.ok and "not installed" in res.error


# ---- HTTP engine ------------------------------------------------------------

def _serve(directory):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # keep test output clean
        pass


def test_http_download_happy(tmp_path):
    srv = tmp_path / "srv"
    srv.mkdir()
    (srv / "clip.mp4").write_bytes(b"x" * 100_000)
    httpd, port = _serve(srv)
    try:
        pct = []
        res = HttpEngine().download(f"http://127.0.0.1:{port}/clip.mp4", str(tmp_path / "out"), {},
                                    on_progress=lambda e: pct.append(e.percent))
        assert res.ok and len(res.files) == 1
        assert Path(res.files[0]).read_bytes() == b"x" * 100_000
        assert pct and pct[-1] == 100.0
    finally:
        httpd.shutdown()



def test_http_extensionless_link_gets_real_extension(tmp_path):
    """Signed CDN links have no extension: the file's bytes decide, so subtitles can follow."""
    srv = tmp_path / "srv"
    srv.mkdir()
    (srv / "lecture").write_bytes(b"\0\0\0\x20ftypisom" + b"x" * 1000)   # served as octet-stream
    (srv / "page").write_bytes(b"<html>not media</html>")
    httpd, port = _serve(srv)
    try:
        out = tmp_path / "out"
        res = HttpEngine().download(f"http://127.0.0.1:{port}/lecture?sig=abc", str(out),
                                    {"name": "المحاضرة 01"})
        assert res.ok and Path(res.files[0]).name == "المحاضرة 01.mp4"
        res = HttpEngine().download(f"http://127.0.0.1:{port}/page", str(out), {})
        assert res.ok and res.files[0].endswith("page.bin")          # unknown stays .bin
    finally:
        httpd.shutdown()

def test_http_resume_ignored_still_reaches_100(tmp_path):
    """A server that ignores Range sends the whole file: progress must count from 0 again."""
    srv = tmp_path / "srv"
    srv.mkdir()
    (srv / "clip.mp4").write_bytes(b"x" * 50_000)
    out = tmp_path / "out"
    out.mkdir()
    (out / "clip.mp4.part").write_bytes(b"x" * 20_000)
    httpd, port = _serve(srv)
    try:
        pct = []
        res = HttpEngine().download(f"http://127.0.0.1:{port}/clip.mp4", str(out), {},
                                    on_progress=lambda e: pct.append(e.percent))
        assert res.ok and Path(res.files[0]).stat().st_size == 50_000 and pct[-1] == 100.0
    finally:
        httpd.shutdown()


class _Redirect(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def do_GET(self):
        _Redirect.seen.append(self.path)
        if self.path.endswith("/go"):
            self.send_response(302)
            self.send_header("Location", "ftp://127.0.0.1/x.mp4")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", "3")
        self.end_headers()
        self.wfile.write(b"abc")

    def log_message(self, *a):
        pass


def test_http_redirect_hops_are_guarded_and_proxy_is_used(tmp_path):
    httpd = socketserver.TCPServer(("127.0.0.1", 0), _Redirect)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        res = HttpEngine().download(f"http://127.0.0.1:{port}/go", str(tmp_path), {})
        assert not res.ok and "scheme" in res.error and not list(tmp_path.glob("go*"))
        _Redirect.seen.clear()        # the same server acting as the proxy for another host
        res = HttpEngine().download("http://media.example/v.mp4", str(tmp_path),
                                    {"proxy": f"http://127.0.0.1:{port}"})
        assert res.ok and _Redirect.seen == ["http://media.example/v.mp4"]
    finally:
        httpd.shutdown()


def test_http_rejects_unsafe_url(tmp_path):
    res = HttpEngine().download("-x--evil", str(tmp_path), {})
    assert not res.ok and "unsafe" in res.error
