"""Local transcription via an external Whisper tool (whisperx), with optional
speaker labels (diarization). The model/tool is external — we just build and
run a hardened command. whisperx `--diarize` tags segments as [SPEAKER_xx].
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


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
    r = subprocess.run(cmd)
    new = [str(p) for p in out.glob("*.srt") if p not in before]
    return {"ok": r.returncode == 0, "subtitles": new, "cmd": " ".join(cmd)}
