"""Audio only, asked after the video, leaves the video alone (real yt-dlp)."""
from __future__ import annotations

import functools
import http.server
import os
import shutil
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core import burn  # noqa: E402
from tarjim.engines.ytdlp import YtDlpEngine, _final_audio_names  # noqa: E402


def test_final_names_include_the_subtitles(tmp_path):
    for n in ("v [1].aud.mp3", "v [1].aud.ar.srt", "v [1].mp4"):
        (tmp_path / n).write_bytes(b"x")
    assert _final_audio_names([str(tmp_path / "v [1].aud.mp3")]) == [str(tmp_path / "v [1].mp3")]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["v [1].ar.srt", "v [1].mp3", "v [1].mp4"]


@pytest.mark.skipif(not all(map(shutil.which, ("ffmpeg", "ffprobe", "yt-dlp"))),
                    reason="needs ffmpeg and yt-dlp")
def test_the_video_stays(tmp_path):
    srv_dir, out = tmp_path / "srv", tmp_path / "out"
    srv_dir.mkdir()
    assert burn.call_ffmpeg("-f", "lavfi", "-i", "color=s=64x64:d=1", "-f", "lavfi", "-i", "sine=d=1",
                            "-shortest", str(srv_dir / "v.mp4")) == 0

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(srv_dir))) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}/v.mp4"
        assert YtDlpEngine().download(url, str(out), {}).ok
        res = YtDlpEngine().download(url, str(out), {"audio_only": True})
        srv.shutdown()
    assert res.ok and res.files == [str(out / "v [v].mp3")]
    assert sorted(p.name for p in out.iterdir()) == ["v [v].mp3", "v [v].mp4"]
