"""Whisper transcription command-building (no model run)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.transcribe import build_command  # noqa: E402


def test_build_command_with_diarize(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_text("x")
    cmd = build_command(str(f), str(tmp_path), model="small", lang="ar", diarize=True)
    assert cmd[0] == "whisperx"
    assert cmd[1] == str(f.resolve())                 # absolute -> safe from option parsing
    assert cmd[cmd.index("--output_format") + 1] == "srt"
    assert cmd[cmd.index("--model") + 1] == "small"
    assert cmd[cmd.index("--language") + 1] == "ar"
    assert "--diarize" in cmd


def test_build_command_defaults_no_diarize(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_text("x")
    cmd = build_command(str(f), str(tmp_path))
    assert "--diarize" not in cmd and "--language" not in cmd
    assert cmd[cmd.index("--model") + 1] == "base"


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_command(str(tmp_path / "nope.mp4"), str(tmp_path))


def test_one_whisper_at_a_time_and_cancel_while_waiting(tmp_path, monkeypatch):
    import threading
    import time

    from tarjim.core import transcribe as tr
    from tarjim.core.burn import Canceled

    media = tmp_path / "v.mp4"
    media.write_bytes(b"\0")
    live = {"now": 0, "max": 0}

    def fake_cpp(m, scratch, **kw):
        live["now"] += 1
        live["max"] = max(live["max"], live["now"])
        time.sleep(0.2)
        live["now"] -= 1
        srt = tmp_path / f"{threading.get_ident()}.srt"
        srt.write_text("x")
        return srt, "ar"

    monkeypatch.setattr(tr, "whisper_cpp", fake_cpp)
    stop = threading.Event()
    stop.set()
    tr._WHISPER_SLOT.acquire()               # another job is transcribing
    try:
        tr.transcribe_beside(media, tmp_path, cancel=stop)
        raise AssertionError("expected Canceled")
    except Canceled:
        pass                                 # gave up waiting, didn't run Whisper
    finally:
        tr._WHISPER_SLOT.release()
    assert live["max"] == 0
    ts = [threading.Thread(target=tr.transcribe_beside, args=(media, tmp_path)) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert live["max"] == 1
