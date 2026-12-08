"""Local transcription via an external Whisper tool (whisperx), with optional
speaker labels (diarization). The model/tool is external — we just build and
run a hardened command. whisperx `--diarize` tags segments as [SPEAKER_xx].
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .burn import niced as _niced

WHISPER_CPP_MODEL = "~/models/ggml-large-v3.bin"
_DETECTED = re.compile(r"auto-detected language:\s*([a-z]{2,3})", re.I)


def build_command(media, out_dir, binary: str = "whisperx", model: str = "base",
                  lang: str | None = None, diarize: bool = False) -> list[str]:
    """Build the transcription command (argument array, no shell)."""
    p = Path(media).expanduser().resolve()   # absolute -> never parsed as an option
    if not p.is_file():
        raise FileNotFoundError(p)
    cmd = [binary, str(p), "--output_dir", str(out_dir),
           "--output_format", "srt", "--model", str(model)]
    if lang:
        cmd += ["--language", str(lang)]
    if diarize:
        cmd.append("--diarize")
    return cmd


def run_transcribe(media, out_dir=None, binary: str = "whisperx", model: str = "base",
                   lang: str | None = None, diarize: bool = False) -> dict:
    if shutil.which(binary) is None:
        raise RuntimeError(f"{binary} is not installed "
                           "(pip install whisperx; --diarize also needs a HuggingFace token)")
    out = Path(out_dir).expanduser() if out_dir else Path(media).expanduser().resolve().parent
    out.mkdir(parents=True, exist_ok=True)
    cmd = build_command(media, str(out), binary=binary, model=model, lang=lang, diarize=diarize)
    before = set(out.glob("*.srt"))
    run_cmd, kw = _niced(cmd)
    r = subprocess.run(run_cmd, **kw)
    new = [str(p) for p in out.glob("*.srt") if p not in before]
    return {"ok": r.returncode == 0, "subtitles": new, "cmd": " ".join(cmd)}


def whisper_cpp(media, out_dir, model: str | None = None) -> tuple[Path, str]:
    """Transcribe with whisper.cpp (``whisper-cli -l auto``). Returns
    (srt_path, detected_lang); raises RuntimeError with a fix hint on failure."""
    from .burn import _ffmpeg

    wbin = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    if not wbin:
        raise RuntimeError("whisper-cli is not installed (brew install whisper-cpp)")
    mp = Path(model or WHISPER_CPP_MODEL).expanduser()
    if not mp.is_file():
        raise RuntimeError(f"Whisper model not found: {mp} (download ggml-large-v3.bin from "
                           "https://huggingface.co/ggerganov/whisper.cpp)")
    wav = Path(out_dir) / "audio.wav"
    src = Path(media).expanduser().resolve()   # absolute -> never parsed as an option
    if _ffmpeg("-i", str(src), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)) != 0:
        raise RuntimeError("could not extract audio for transcription")
    base = Path(out_dir) / "whisper_out"
    cmd, kw = _niced([wbin, "-m", str(mp), "-f", str(wav), "-l", "auto", "-osrt", "-of", str(base)])
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    srt = base.with_suffix(".srt")
    if r.returncode != 0 or not srt.is_file() or srt.stat().st_size == 0:
        raise RuntimeError("Whisper transcription failed")
    m = _DETECTED.search((r.stdout or "") + (r.stderr or ""))
    return srt, (m.group(1).lower() if m else "en")
