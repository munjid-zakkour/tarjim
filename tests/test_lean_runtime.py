"""Resource use: heavy subprocesses run niced; re-encodes are serialized."""
from __future__ import annotations

import os
import threading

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
