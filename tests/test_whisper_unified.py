"""One Whisper path: whisper.cpp (GPU when available) first, whisperx fallback."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import tarjim.core.transcribe as tr

_SRT = "1\n00:00:00,200 --> 00:00:01,500\nhello\n"


def test_ggml_model_resolution(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "WHISPER_CPP_MODEL", str(tmp_path / "ggml-large-v3.bin"))
    (tmp_path / "ggml-small.bin").write_bytes(b"\0")
    own = tmp_path / "mine.bin"
    own.write_bytes(b"\0")
    assert tr.ggml_model(str(own)) == own
    assert tr.ggml_model("small") == tmp_path / "ggml-small.bin"
    for other in (None, "base", "../x"):          # missing / unsafe -> the default
        assert tr.ggml_model(other) == tmp_path / "ggml-large-v3.bin"


def test_forced_language_is_passed_and_validated(tmp_path, monkeypatch):
    import tarjim.core.burn as burn
    model = tmp_path / "m.bin"
    model.write_bytes(b"\0")
    seen = []

    def fake_run(cmd, **kw):
        seen.append(cmd[cmd.index("-l") + 1])
        Path(cmd[cmd.index("-of") + 1] + ".srt").write_text(_SRT, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(tr.shutil, "which", lambda b: "/bin/whisper-cli" if b == "whisper-cli" else None)
    monkeypatch.setattr(burn, "call_ffmpeg", lambda *a, **k: 0)
    monkeypatch.setattr(tr, "run_until", lambda cmd, cancel=None, **kw: fake_run(cmd))
    assert tr.whisper_cpp(tmp_path / "v.mp4", tmp_path, model=str(model), lang="ar")[1] == "ar"
    tr.whisper_cpp(tmp_path / "v.mp4", tmp_path, model=str(model), lang="-x;y")
    assert seen == ["ar", "auto"]


def test_beside_names_by_language_and_falls_back_to_whisperx(tmp_path, monkeypatch):
    media = tmp_path / "talk.mp4"
    media.write_bytes(b"\0")

    def cpp(m, out, model=None, lang=None, cancel=None):
        p = Path(out) / "whisper_out.srt"
        p.write_text(_SRT, encoding="utf-8")
        return p, "de"
    monkeypatch.setattr(tr, "whisper_cpp", cpp)
    srt, lang = tr.transcribe_beside(media, tmp_path)
    assert (srt, lang) == (tmp_path / "talk.de.srt", "de") and srt.read_text(encoding="utf-8") == _SRT

    def no_cpp(*a, **k):
        raise RuntimeError("whisper-cli is not installed (brew install whisper-cpp)")

    def wx(m, out, model="base", lang=None, **k):
        p = Path(out) / "talk.srt"
        p.write_text(_SRT, encoding="utf-8")
        return {"ok": True, "subtitles": [str(p)]}
    monkeypatch.setattr(tr, "whisper_cpp", no_cpp)
    monkeypatch.setattr(tr, "run_transcribe", wx)
    monkeypatch.setattr(tr.shutil, "which", lambda b: "/bin/whisperx" if b == "whisperx" else None)
    assert tr.transcribe_beside(media, tmp_path, lang="ar")[0] == tmp_path / "talk.ar.srt"

    monkeypatch.setattr(tr.shutil, "which", lambda b: None)       # neither tool -> clear hint
    with pytest.raises(RuntimeError, match="brew install whisper-cpp"):
        tr.transcribe_beside(media, tmp_path)
