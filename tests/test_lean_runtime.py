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

    def fake_ffmpeg(*args):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        threading.Event().wait(0.05)
        with lock:
            active[0] -= 1
        return 1
    monkeypatch.setattr(burn, "_ffmpeg", fake_ffmpeg)
    ts = [threading.Thread(target=burn.burn, args=("v.mp4", "a.ass", tmp_path / f"o{i}.mp4"))
          for i in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak[0] == 1
