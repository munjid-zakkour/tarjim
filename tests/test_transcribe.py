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
