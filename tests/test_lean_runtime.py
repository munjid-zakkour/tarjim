"""Resource use: heavy subprocesses run niced; re-encodes are serialized."""
from __future__ import annotations

import os
import threading
import time

import pytest

from tarjim.core import burn


@pytest.mark.skipif(os.name == "nt", reason="POSIX nice")
def test_heavy_work_is_niced():
    cmd, kw = burn.niced(["ffmpeg", "-i", "x"])
    assert cmd[-3:] == ["ffmpeg", "-i", "x"] and cmd[1:3] == ["-n", "10"] and kw == {}


def test_burns_run_one_at_a_time(monkeypatch, tmp_path):
    active, peak, lock = [0], [0], threading.Lock()

    def fake_ffmpeg(*args, **kw):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        threading.Event().wait(0.05)
        with lock:
            active[0] -= 1
        return 1
    monkeypatch.setattr(burn, "_ffmpeg", fake_ffmpeg)
    ts = [threading.Thread(target=burn.burn, args=("v.mp4", "a.ass", tmp_path / f"o{i}.mp4"),
                           kwargs={"hwaccel": "cpu"})
          for i in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak[0] == 1


@pytest.mark.skipif(os.name == "nt", reason="a POSIX shell script stands in for ffmpeg")
def test_burn_reports_percent_speed_and_eta(monkeypatch, tmp_path):
    """ffmpeg -progress lines -> (percent, speed, eta); a busy encoder says it is waiting."""
    script = tmp_path / "ffmpeg"
    script.write_text("#!/bin/sh\nprintf 'out_time_us=30000000\\nspeed=2.0x\\nprogress=continue\\n"
                      "out_time_us=60000000\\nspeed=2.0x\\nprogress=end\\n'\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    seen = []
    assert burn._ffmpeg("-i", "x", on_progress=lambda *a: seen.append(a), duration=120.0) == 0
    assert seen == [(25.0, "2.0x", "0:45"), (50.0, "2.0x", "0:30")]
    assert burn._progress_values(3600, 7300, "1.0x") == (3600 / 7300 * 100, "1.0x", "1:01:40")
    assert burn._progress_values(5, 10, "N/A") == (50.0, "N/A", "")

    monkeypatch.setattr(burn, "ffprobe_duration", lambda v: 10.0)
    monkeypatch.setattr(burn, "_ffmpeg", lambda *a, **k: 1)
    events = []
    burn._ENCODE_SLOT.acquire()
    t = threading.Thread(target=burn.burn, args=("v.mp4", "a.ass", tmp_path / "o.mp4"),
                         kwargs={"on_progress": lambda *a: events.append(a), "hwaccel": "cpu"})
    t.start()
    threading.Event().wait(0.1)
    burn._ENCODE_SLOT.release()
    t.join()
    assert events == [(0.0, burn.WAITING, "")]


@pytest.mark.skipif(os.name == "nt", reason="a POSIX shell script stands in for ffmpeg")
def test_cancel_stops_a_running_burn_and_removes_the_partial_file(monkeypatch, tmp_path):
    script = tmp_path / "ffmpeg"     # an endless encode: progress ticks until killed
    script.write_text("#!/bin/sh\nfor a in \"$@\"; do out=$a; done; : > \"$out\"\n"
                      "while :; do echo progress=continue; sleep 0.1; done\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(burn, "ffprobe_duration", lambda v: 60.0)
    out, stop = tmp_path / "v.burned.mp4", threading.Event()
    threading.Timer(0.4, stop.set).start()
    t0 = time.monotonic()
    assert burn.burn("v.mp4", "a.ass", out, hwaccel="cpu", cancel=stop) is False
    assert time.monotonic() - t0 < 3 and not out.exists()

    out.write_bytes(b"earlier burn")             # canceled while queued: ffmpeg never ran,
    burn._ENCODE_SLOT.acquire()                   # so the earlier burned file stays
    try:
        stop = threading.Event()
        threading.Timer(0.2, stop.set).start()
        assert burn.burn("v.mp4", "a.ass", out, hwaccel="cpu", cancel=stop) is False
    finally:
        burn._ENCODE_SLOT.release()
    assert out.read_bytes() == b"earlier burn"


def test_cancel_during_post_processing_cancels_the_job(tmp_path, monkeypatch):
    from tarjim.core.job import JobState
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store

    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    stop = threading.Event()

    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[str(video)])

    def fake_subtitles(self, files, opts):
        assert self._cancel is stop
        stop.set()                                   # the user cancels mid-burn
        return None, []
    monkeypatch.setattr(Orchestrator, "_subtitles", fake_subtitles)
    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    job = orch.run(orch.add("https://x.com/v"), {"burn": True}, cancel=stop)
    assert job.state == JobState.CANCELED and job.files == [str(video)]
