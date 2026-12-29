"""Download again fetches a new copy; a burned video is never burned a second time."""
from __future__ import annotations

import functools
import http.server
import os
import shutil
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.api.server import _opts_from  # noqa: E402
from tarjim.core import burn  # noqa: E402
from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.store import Store  # noqa: E402

URL = "https://e.com/v"


class Eng:
    """yt-dlp's behaviour: a finished file of the same name is reused."""
    name = "fake"

    def __init__(self, video, fails=False):
        self.video, self.fails, self.calls = video, fails, []

    def download(self, url, out_dir, opts, on_progress=None, cancel=None):
        self.calls.append(opts)
        if self.video.exists():
            return EngineResult(ok=True, files=[str(self.video)], reused=[str(self.video)])
        if self.fails:
            return EngineResult(ok=False, error="network")
        self.video.write_bytes(b"new")
        return EngineResult(ok=True, files=[str(self.video)])


def _run(tmp_path, opts, burned=False, fails=False, monkeypatch=None):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"old")
    monkeypatch.setattr("tarjim.core.orchestrator.is_burned", lambda f: burned)
    eng = Eng(video, fails)
    with Store(":memory:") as st:
        orch = Orchestrator(st, str(tmp_path), ytdlp=eng, http=eng)
        orch.run(orch.add(URL), opts)
    return video.read_bytes(), eng.calls


def test_download_again_replaces_the_finished_file(tmp_path, monkeypatch):
    data, calls = _run(tmp_path, {"overwrite": True}, monkeypatch=monkeypatch)
    assert data == b"new" and len(calls) == 2


@pytest.mark.parametrize("burned", [False, True])
def test_a_failed_new_download_keeps_the_old_file(tmp_path, monkeypatch, burned):
    data, _ = _run(tmp_path, {"overwrite": True}, burned=burned, fails=True, monkeypatch=monkeypatch)
    assert data == b"old" and [p.name for p in tmp_path.iterdir()] == ["v.mp4"]


def test_an_unburned_leftover_is_reused(tmp_path, monkeypatch):
    """A canceled burn's download: Retry must not fetch it again."""
    data, calls = _run(tmp_path, {"archive": "a.txt"}, monkeypatch=monkeypatch)
    assert data == b"old" and len(calls) == 1


def test_a_burned_file_is_never_taken_for_the_original(tmp_path, monkeypatch):
    data, calls = _run(tmp_path, {"archive": "a.txt"}, burned=True, monkeypatch=monkeypatch)
    assert data == b"new" and calls[1]["archive"] is None
    assert (tmp_path / "v.burned.mp4").read_bytes() == b"old"      # kept until a new burn replaces it


def test_page_option_asks_for_a_new_copy():
    assert _opts_from({"url": "u", "redownload": True})["overwrite"] is True
    assert "overwrite" not in _opts_from({"url": "u"})


@pytest.mark.skipif(not all(map(shutil.which, ("ffmpeg", "ffprobe", "yt-dlp"))) or not burn.has_libass(),
                    reason="needs ffmpeg with libass and yt-dlp")
def test_burning_again_starts_from_a_new_download(tmp_path):
    srv_dir, out = tmp_path / "srv", tmp_path / "out"
    srv_dir.mkdir()
    assert burn.call_ffmpeg("-f", "lavfi", "-i", "color=c=black:s=320x180:d=1", "-c:v", "libx264",
                            str(srv_dir / "v.mp4")) == 0
    srt = tmp_path / "s.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        gets = 0

        def log_message(self, *a):
            pass

        def do_GET(self):
            Quiet.gets += 1
            super().do_GET()

    handler = functools.partial(Quiet, directory=str(srv_dir))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as srv, Store(":memory:") as st:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        orch, sources = Orchestrator(st, str(out)), []
        real = burn.burn_subtitles

        def spy(video, *a, **k):
            sources.append(burn.is_burned(video))
            return real(video, *a, **k)
        burn.burn_subtitles = spy
        try:
            for _ in range(2):
                opts = {"engine": "yt-dlp", "burn": True, "hwaccel": "cpu", "sub_file": [f"en={srt}"]}
                job = orch.run(orch.add(f"http://127.0.0.1:{srv.server_port}/v.mp4", engine="yt-dlp"), opts)
                assert job.state.value == "completed" and not job.error
        finally:
            burn.burn_subtitles = real
            srv.shutdown()
    assert sources == [False, False]                         # both burns had an unburned source
    assert [p.name for p in out.glob("*.mp4")] == ["v [v].mp4"] and burn.is_burned(out / "v [v].mp4")
