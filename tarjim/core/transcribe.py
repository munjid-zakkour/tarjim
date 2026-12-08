"""Local transcription with an external Whisper tool — we just build and run a
hardened command.

* **whisper.cpp** (``whisper-cli``) is the default everywhere: it runs on the GPU when
  its build has a GPU backend (Metal on Apple Silicon — the Homebrew build; CUDA/Vulkan
  builds on Windows/Linux) and on the CPU otherwise.
* **whisperx** is the fallback when whisper.cpp is missing, and the only tool for
  speaker labels (``--diarize`` tags segments as [SPEAKER_xx]).
"""
from __future__ import annotations

import re
import shutil
import threading
from pathlib import Path

from .burn import Canceled, run_until
from .burn import niced as _niced
from .lang import is_lang

WHISPER_CPP_MODEL = "~/models/ggml-large-v3.bin"
# one transcription at a time: each loads a large model into RAM/VRAM (parallel jobs queue)
_WHISPER_SLOT = threading.BoundedSemaphore(1)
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
                   lang: str | None = None, diarize: bool = False, cancel=None) -> dict:
    if shutil.which(binary) is None:
        raise RuntimeError(f"{binary} is not installed "
                           "(pip install whisperx; --diarize also needs a HuggingFace token)")
    out = Path(out_dir).expanduser() if out_dir else Path(media).expanduser().resolve().parent
    out.mkdir(parents=True, exist_ok=True)
    cmd = build_command(media, str(out), binary=binary, model=model, lang=lang, diarize=diarize)
    before = set(out.glob("*.srt"))
    run_cmd, kw = _niced(cmd)
    r = run_until(run_cmd, cancel, **kw)
    new = [str(p) for p in out.glob("*.srt") if p not in before]
    return {"ok": r.returncode == 0, "subtitles": new, "cmd": " ".join(cmd)}


def ggml_model(model: str | None = None) -> Path:
    """A whisper.cpp model file: a ``.bin`` path, a name found as
    ``~/models/ggml-<name>.bin`` (e.g. ``small``), else the default large-v3."""
    default = Path(WHISPER_CPP_MODEL).expanduser()
    if model:
        p = Path(model).expanduser()
        if p.is_file():
            return p
        if re.fullmatch(r"[\w.-]+", model):
            named = default.parent / f"ggml-{model}.bin"
            if named.is_file():
                return named
    return default


def gpu_backend() -> str | None:
    """The GPU whisper.cpp will use here, when it can tell without running it."""
    import platform
    import sys
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "Metal"
    return None


def whisper_cpp(media, out_dir, model: str | None = None,
                lang: str | None = None, cancel=None) -> tuple[Path, str]:
    """Transcribe with whisper.cpp (``whisper-cli -l auto|LANG``). Returns
    (srt_path, language); raises RuntimeError with a fix hint on failure."""
    from .burn import call_ffmpeg

    wbin = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    if not wbin:
        raise RuntimeError("whisper-cli is not installed (brew install whisper-cpp)")
    mp = ggml_model(model)
    if not mp.is_file():
        raise RuntimeError(f"Whisper model not found: {mp} (download ggml-large-v3.bin from "
                           "https://huggingface.co/ggerganov/whisper.cpp)")
    wav = Path(out_dir) / "audio.wav"
    src = Path(media).expanduser().resolve()   # absolute -> never parsed as an option
    code = call_ffmpeg("-i", str(src), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav),
                   cancel=cancel)
    if cancel is not None and cancel.is_set():
        raise Canceled("canceled")
    if code != 0:
        raise RuntimeError("could not extract audio for transcription")
    base = Path(out_dir) / "whisper_out"
    lang = lang.lower() if is_lang(lang) else None
    cmd, kw = _niced([wbin, "-m", str(mp), "-f", str(wav), "-l", lang or "auto",
                      "-osrt", "-of", str(base)])
    r = run_until(cmd, cancel, capture=True, **kw)
    srt = base.with_suffix(".srt")
    if r.returncode != 0 or not srt.is_file() or srt.stat().st_size == 0:
        raise RuntimeError("Whisper transcription failed")
    if lang:
        return srt, lang
    m = _DETECTED.search((r.stdout or "") + (r.stderr or ""))
    return srt, (m.group(1).lower() if m else "en")


def transcribe_beside(media, dest_dir, lang: str | None = None,
                      model: str | None = None, cancel=None) -> tuple[Path, str]:
    """Transcribe ``media`` into ``dest_dir/<stem>.<lang>.srt``: whisper.cpp first
    (GPU when available), whisperx if whisper.cpp can't run. Returns (srt, lang);
    raises RuntimeError (with an install hint) when neither works."""
    import tempfile
    media = Path(media).expanduser().resolve()
    while not _WHISPER_SLOT.acquire(timeout=0.5):
        if cancel is not None and cancel.is_set():
            raise Canceled("canceled while waiting for Whisper")
    try:
        with tempfile.TemporaryDirectory(prefix="tarjim_whisper_") as scratch:
            try:
                srt, got = whisper_cpp(media, scratch, model=model, lang=lang, cancel=cancel)
            except RuntimeError as first:
                if isinstance(first, Canceled) or not shutil.which("whisperx"):
                    raise
                name = model if model and re.fullmatch(r"[\w.-]+", model) else "base"
                res = run_transcribe(media, scratch, model=name, lang=lang, cancel=cancel)
                if not (res["ok"] and res["subtitles"]):
                    raise RuntimeError(f"Whisper transcription failed ({first})") from first
                srt, got = Path(res["subtitles"][0]), (lang or "und")
            dest = Path(dest_dir).expanduser() / f"{media.stem}.{got}.srt"
            shutil.move(str(srt), dest)
    finally:
        _WHISPER_SLOT.release()
    return dest, got
