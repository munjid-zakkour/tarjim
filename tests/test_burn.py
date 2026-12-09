"""Subtitle-burn tests: pure logic runs everywhere; the ffmpeg round-trip is
skipped when ffmpeg/ffprobe are absent."""
from __future__ import annotations

import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from tarjim.core import burn

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None

_SRT = """1
00:00:00,200 --> 00:00:01,500
مرحبا بالعالم

2
00:00:01,600 --> 00:00:02,800
السلام عليكم
"""


# ---- pure logic (no ffmpeg) ---------------------------------------------------

def test_ass_filter_expr_requires_complex_shaping():
    expr = burn.ass_filter_expr("/tmp/a:b/sub.ass")
    assert "shaping=complex" in expr          # the Arabic letter-joining fix
    assert r"\:" in expr                       # ':' escaped so ffmpeg parses the path



@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_ass_filter_survives_awkward_folder_names(tmp_path):
    """':', ',', quotes and brackets in the path (Windows 'C:', "Ali's talk [1]") still parse."""
    # Windows forbids ':' in a folder name; its temp path already starts with "C:"
    d = tmp_path / ("x, a's [1];b" if sys.platform == "win32" else "C:x, a's [1];b")
    d.mkdir()
    ass = d / "s.ass"
    ass.write_text("[Script Info]\nScriptType: v4.00+\n\n[Events]\n"
                   "Format: Layer, Start, End, Style, Text\n", encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=black:s=32x32:d=1", "-vf", burn.ass_filter_expr(ass),
                        "-frames:v", "1", str(tmp_path / "o.png")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_bundled_arabic_font_is_shipped_and_used():
    # the font + its OFL must exist so burning works without system fonts
    assert (burn.BUNDLED_FONTS_DIR / "Amiri-Regular.ttf").is_file()
    assert (burn.BUNDLED_FONTS_DIR / "OFL.txt").is_file()
    for f in ("Cairo-VariableFont.ttf", "Cairo-OFL.txt", "Tajawal-Regular.ttf", "Tajawal-OFL.txt"):
        assert (burn.BUNDLED_FONTS_DIR / f).is_file(), f
    assert burn.DEFAULT_STYLE["font"] == burn.BUNDLED_FONT       # default uses the bundled family
    assert "fontsdir=" in burn.ass_filter_expr("/tmp/sub.ass")   # libass pointed at the bundle


def test_encoder_args_crf_hw_and_bitrate(monkeypatch):
    assert burn._encoder_args(18, "cpu", None) == ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    assert burn._encoder_args(18, "videotoolbox", None)[:2] == ["-c:v", "h264_videotoolbox"]
    br = burn._encoder_args(20, "cpu", 800)
    assert "-b:v" in br and "800k" in br       # size-cap path uses target bitrate, not crf
    monkeypatch.setattr(burn, "detect_hwaccel", lambda: "videotoolbox")
    monkeypatch.setattr(burn.sys, "platform", "darwin")          # unset -> hardware on macOS
    assert burn._encoder_args(18, None, None)[:2] == ["-c:v", "h264_videotoolbox"]
    monkeypatch.setattr(burn, "detect_hwaccel", lambda: "")       # none works -> x264
    assert burn._encoder_args(18, None, None)[1] == "libx264"
    monkeypatch.setattr(burn.sys, "platform", "linux")            # elsewhere: x264 unless asked
    assert burn._encoder_args(18, None, None)[1] == "libx264"



def test_size_target_reencodes_once_when_over(tmp_path, monkeypatch):
    """One-pass x264 can overshoot: the burn is redone once at a bitrate scaled by the miss;
    a second miss keeps the file (oversized beats nothing)."""
    monkeypatch.setattr(burn, "ffprobe_duration", lambda _v: 1.0)
    for sizes, calls in (([12_000, 9_000], 2), ([12_000, 11_000], 2), ([9_000], 1)):
        rates, left = [], list(sizes)

        def fake_ffmpeg(*args, rates=rates, left=left, **kw):
            rates.append(int(args[args.index("-b:v") + 1].rstrip("k")))
            Path(args[-1]).write_bytes(b"\0" * left.pop(0))
            return 0
        monkeypatch.setattr(burn, "call_ffmpeg", fake_ffmpeg)
        out = tmp_path / "o.mp4"
        assert burn.burn("v.mp4", "s.ass", out, max_size_mb=0.01)       # 10,000 bytes
        assert len(rates) == calls and out.exists() and rates == sorted(rates, reverse=True)


def test_failed_burn_keeps_the_previous_burned_file(tmp_path, monkeypatch):
    """A re-burn that fails or is canceled must not delete the burn that already worked."""
    monkeypatch.setattr(burn, "ffprobe_duration", lambda _v: 1.0)

    def fake_ffmpeg(*args, **kw):
        Path(args[-1]).write_bytes(b"half")          # partial output, then an error
        return 1
    monkeypatch.setattr(burn, "call_ffmpeg", fake_ffmpeg)
    out = tmp_path / "v.burned.mp4"
    out.write_bytes(b"good")
    assert not burn.burn("v.mp4", "s.ass", out)
    assert out.read_bytes() == b"good" and [p.name for p in tmp_path.iterdir()] == [out.name]


def test_compute_bitrate_k(monkeypatch):
    monkeypatch.setattr(burn, "ffprobe_duration", lambda _v: 600.0)
    # decimal MB, 3% margin, the burn's 192k audio
    assert burn.compute_bitrate_k("x", 64) == pytest.approx(64 * 8000 / 600 * 0.97 - 192, abs=1)
    monkeypatch.setattr(burn.sys, "platform", "darwin")
    assert burn._encoder_args(18, "auto", 600)[1] == "libx264"   # a size target -> x264
    monkeypatch.setattr(burn, "ffprobe_duration", lambda _v: 3600.0)
    assert burn.compute_bitrate_k("x", 1) == 250     # tiny target over a long clip clamps to 250k
    monkeypatch.setattr(burn, "ffprobe_duration", lambda _v: None)
    assert burn.compute_bitrate_k("x", 64) is None   # undurable -> no cap


# ---- ffmpeg round-trip --------------------------------------------------------

@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_srt_to_ass_injects_style(tmp_path: Path):
    srt = tmp_path / "s.srt"
    srt.write_text(_SRT, encoding="utf-8")
    ass = tmp_path / "s.ass"
    assert burn.srt_to_ass(srt, ass, {"font": "TajawalX"})
    text = ass.read_text(encoding="utf-8")
    assert "Style: Bottom,TajawalX," in text           # our style block was injected
    assert "Dialogue:" in text and ",Bottom," in text   # events point at it
    assert not (tmp_path / "s.raw.ass").exists()         # scratch cleaned up


@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_burn_roundtrip_produces_video(tmp_path: Path):
    video = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=320x240:d=1",
                    "-f", "lavfi", "-i", "anullsrc", "-shortest",
                    "-c:v", "libx264", "-t", "1", str(video)], check=True)
    srt = tmp_path / "clip.ar.srt"
    srt.write_text(_SRT, encoding="utf-8")
    out = tmp_path / "clip.burned.mp4"
    assert burn.burn_subtitles(video, srt, out, crf=28)
    assert out.exists() and out.stat().st_size > 0
    assert burn.ffprobe_duration(out) and burn.ffprobe_duration(out) > 0


# ---- orchestrator wiring (ffmpeg-free; burn mocked) ---------------------------

def _fake_media(tmp_path: Path):
    stem = "clip [abc123]"            # yt-dlp style name with glob-special [id]
    video = tmp_path / f"{stem}.mp4"
    video.write_bytes(b"\0")
    (tmp_path / f"{stem}.ar.srt").write_text(_SRT, encoding="utf-8")
    (tmp_path / f"{stem}.en.srt").write_text(_SRT, encoding="utf-8")
    return str(video)


def test_orchestrator_burn_selects_and_appends(tmp_path, monkeypatch):
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store

    video = _fake_media(tmp_path)
    calls = {}

    def fake_burn(v, primary, out_path, *, secondary_srt=None, **kw):
        calls["primary"] = Path(primary).name
        calls["secondary"] = Path(secondary_srt).name if secondary_srt else None
        Path(out_path).write_bytes(b"\0")
        return True

    monkeypatch.setattr(burn, "burn_subtitles", fake_burn)

    class Eng:
        name = "fake"
        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[video])

    with Store(":memory:") as st:
        orch = Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())

        job = orch.run(orch.add("https://x.com/v"), {"burn": True})
        assert calls["primary"].endswith(".ar.srt")        # Arabic preferred by default
        assert job.opts["burned_only"] and not any(f.endswith(".burned.mp4") for f in job.files)

        orch.run(orch.add("https://x.com/v"), {"burn": True, "burn_lang": "en"})
        assert calls["primary"].endswith(".en.srt")         # explicit language wins

        orch.run(orch.add("https://x.com/v"), {"burn": True, "dual_burn": "ar+en"})
        assert calls["primary"].endswith(".ar.srt") and calls["secondary"].endswith(".en.srt")



def test_orchestrator_burn_failure_is_reported(tmp_path, monkeypatch):
    """A failed encode, or hard mode with no subtitles, completes with a warning — not silently."""
    from tarjim.core.job import JobState
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store

    video = _fake_media(tmp_path)
    monkeypatch.setattr(burn, "burn_subtitles", lambda *a, **kw: False)

    class Eng:
        name = "fake"
        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[video])

    with Store(":memory:") as st:
        orch = Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
        job = orch.run(orch.add("https://x.com/v"), {"burn": True, "dual": "ar+en"})
        assert job.state == JobState.COMPLETED and "burning failed" in job.error
        monkeypatch.setattr(burn, "last_ffmpeg_error", lambda: "Invalid data found")
        job = orch.run(orch.add("https://x.com/v"), {"burn": True})
        assert "burning failed (Invalid data found)" in job.error           # ffmpeg's own reason
        assert any(f.endswith(".ar+en.srt") for f in job.files)   # finished steps stay listed
        with pytest.raises(RuntimeError, match="burning failed"):
            orch.reburn([video], {})                                # the web re-burn

        for srt in tmp_path.glob("*.srt"):
            srt.unlink()
        job = orch.run(orch.add("https://x.com/v"), {"burn": True})
        assert job.state == JobState.COMPLETED and job.error == "no subtitles to burn"

        # why there were none: yt-dlp's subtitle fetch failed (kept as a warning, not fatal)
        Eng.download = lambda self, *a, **kw: EngineResult(
            ok=True, files=[video], error="Unable to download video subtitles for 'ar': HTTP Error 429")
        job = orch.run(orch.add("https://x.com/v"), {"burn": True})
        assert job.state == JobState.COMPLETED
        assert job.error == "no subtitles to burn; Unable to download video subtitles for 'ar': HTTP Error 429"

# ---- presets, max-height, doctor helpers -------------------------------------

def test_builtin_presets_and_store_override():
    from tarjim.core.presets import BUILTIN, resolve
    from tarjim.store import Store

    assert BUILTIN["whatsapp"]["max_size"] == 64 and BUILTIN["whatsapp"]["burn"] is True
    assert BUILTIN["study"]["burn"] and BUILTIN["study"]["embed_subs"]  # both modes
    with Store(":memory:") as st:
        assert resolve("social", st) == BUILTIN["social"]        # built-in when unsaved
        st.save_preset("social", {"crf": 10})
        assert resolve("social", st) == {"crf": 10}              # saved overrides built-in
        assert resolve("nope", st) is None


def test_max_height_builds_capped_format():
    from tarjim.engines.ytdlp import YtDlpEngine
    argv, _ = YtDlpEngine()._build("https://x.com/v", "/tmp", {"max_height": 720})
    i = argv.index("-f")
    assert "height<=720" in argv[i + 1]
    # an explicit format wins over the cap
    argv2, _ = YtDlpEngine()._build("https://x.com/v", "/tmp",
                                    {"max_height": 720, "format_sel": "bestaudio"})
    assert argv2[argv2.index("-f") + 1] == "bestaudio"


def test_doctor_helpers_do_not_crash():
    assert isinstance(burn.has_libass(), bool)
    assert isinstance(burn.arabic_fonts_installed(), list)


def test_style_line_uses_overrides():
    st = {**burn.DEFAULT_STYLE, "font": "Scheherazade", "font_size": 44}
    line = burn._style_line("Bottom", st, st["font_size"], 2, st["margin_v"])
    assert line.startswith("Style: Bottom,Scheherazade,44,")   # font + size flow through


def _orch_with_video(tmp_path, monkeypatch, files):
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store

    class Eng:
        name = "fake"
        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=files)

    st = Store(":memory:")
    return Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())


def test_burn_whisper_fallback_when_no_subs(tmp_path, monkeypatch):
    import tarjim.core.transcribe as tr

    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")          # video only, no .srt sidecar
    burned = {}

    def fake_transcribe(media, dest_dir, lang=None, model=None, cancel=None):
        srt = tmp_path / "clip [z9].ar.srt"
        srt.write_text(_SRT, encoding="utf-8")
        return srt, "ar"

    monkeypatch.setattr(tr, "transcribe_beside", fake_transcribe)
    monkeypatch.setattr(burn, "burn_subtitles",
                        lambda v, p, out, **kw: (burned.update(src=Path(p).name)
                                                 or Path(out).write_bytes(b"\0") or True))
    orch = _orch_with_video(tmp_path, monkeypatch, [str(video)])
    job = orch.run(orch.add("https://x.com/v"), {"burn": True, "whisper": True})
    assert burned["src"].endswith(".ar.srt")
    assert job.opts["burned_only"] and not any(f.endswith(".burned.mp4") for f in job.files)


def test_load_sub_file_local_and_lang(tmp_path):
    from tarjim.core.subtitle_steps import load_sub_file

    ext = tmp_path / "mysubs.srt"
    ext.write_text(_SRT, encoding="utf-8")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    lang, path = load_sub_file(f"en={ext}", str(scratch))
    assert lang == "en" and "-->" in path.read_text(encoding="utf-8")
    assert load_sub_file(str(ext), str(scratch))[0] == "ar"     # no LANG=: guessed (Arabic text)
    assert load_sub_file("fr=/no/such/file.srt", str(scratch)) is None


def test_burn_sub_file_overrides(tmp_path, monkeypatch):
    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")
    (tmp_path / "clip [z9].ar.srt").write_text(_SRT, encoding="utf-8")
    ext = tmp_path / "french.srt"
    ext.write_text(_SRT, encoding="utf-8")
    seen = {}
    monkeypatch.setattr(burn, "burn_subtitles",
                        lambda v, p, out, **kw: (seen.update(src=Path(p).name)
                                                 or Path(out).write_bytes(b"\0") or True))
    orch = _orch_with_video(tmp_path, monkeypatch, [str(video)])
    orch.run(orch.add("https://x.com/v"),
             {"burn": True, "sub_file": f"fr={ext}", "burn_lang": "fr"})
    assert seen["src"] == "clip [z9].fr.srt"                     # external sub chosen,
    assert (tmp_path / "clip [z9].fr.srt").exists()              # and kept beside the video



def test_external_sub_is_kept_processed_and_listed(tmp_path, monkeypatch):
    """--sub-file tracks stay beside the video, already shifted/cleaned like the muxed
    one, and appear in job.files (the Laravel panel's tracks column reads them)."""
    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")
    ext = tmp_path / "arabic.srt"
    ext.write_text(_SRT, encoding="utf-8")
    monkeypatch.setattr(burn, "mux_subs", lambda v, tracks: True)
    orch = _orch_with_video(tmp_path, monkeypatch, [str(video)])
    job = orch.run(orch.add("https://x.com/v"),
                   {"_self_mux": True, "sub_file": f"ar={ext}", "sub_offset": 2})
    kept = tmp_path / "clip [z9].ar.srt"
    assert str(kept) in job.files
    assert kept.read_text(encoding="utf-8") != _SRT                 # the offset was applied
    assert ext.read_text(encoding="utf-8") == _SRT                  # the user's file is untouched

def test_burn_translate_adds_target(tmp_path, monkeypatch):
    import tarjim.core.subs as subs_mod

    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")
    (tmp_path / "clip [z9].ar.srt").write_text(_SRT, encoding="utf-8")

    def fake_translate(src, out, frm, to, cancel=None):
        Path(out).write_text(_SRT, encoding="utf-8")
        return True

    seen = {}
    monkeypatch.setattr(subs_mod, "translate_file", fake_translate)
    monkeypatch.setattr(burn, "burn_subtitles",
                        lambda v, p, out, **kw: (seen.update(src=Path(p).name)
                                                 or Path(out).write_bytes(b"\0") or True))
    orch = _orch_with_video(tmp_path, monkeypatch, [str(video)])
    orch.run(orch.add("https://x.com/v"),
             {"burn": True, "translate": "en", "burn_lang": "en"})
    assert seen["src"] == "clip [z9].en.srt"                     # translated track burned
    assert (tmp_path / "clip [z9].en.srt").exists()              # ...and kept as a sidecar


def test_burn_whisper_missing_is_graceful(tmp_path, monkeypatch):
    import tarjim.core.transcribe as tr

    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")

    def boom(*a, **k):
        raise RuntimeError("whisper-cli is not installed")

    monkeypatch.setattr(tr, "transcribe_beside", boom)
    orch = _orch_with_video(tmp_path, monkeypatch, [str(video)])
    job = orch.run(orch.add("https://x.com/v"), {"burn": True, "whisper": True})
    assert not any(f.endswith(".burned.mp4") for f in job.files)   # no burn, no crash
    assert job.state.value == "completed"                          # download still succeeded


def test_typed_crf_means_x264_but_preset_crf_keeps_the_default():
    from tarjim.api import server
    assert server._opts_from({"crf": "22"})["hwaccel"] == "cpu"
    assert "hwaccel" not in server._opts_from({"preset": "social"})     # preset crf: default
    assert server._opts_from({"crf": "22", "hw": True})["hwaccel"] == "auto"


def test_hw_bitrate_follows_resolution_and_fps(monkeypatch):
    def probe(out):
        monkeypatch.setattr(burn.subprocess, "run",
                            lambda *a, **k: types.SimpleNamespace(stdout=out))
        return burn.hw_bitrate_k("v.mp4")
    assert probe("1920,1080,30/1\n") == 8000
    assert 4000 < probe("1280,720,30000/1001\n") < 5000
    assert 20000 < probe("3840,2160,30/1\n") < 25000
    assert 11000 < probe("1920,1080,60/1\n") < 13000
    assert probe("320,180,25/1\n") == 1500                # floor
    assert probe("") == 8000 and probe("1920,1080,0/0\n") == 8000   # unreadable -> 8M
    # never far above what the source itself carries
    assert probe("1280,720,30/1,387231\n441000\n") == 1161          # 3x the 0.39M stream
    assert probe("1280,720,30/1,N/A\n520000\n") == 1560             # webm: the file's rate
    assert probe("1920,1080,30/1,20000000\n") == 8000                # rich source: no change
    assert probe("320,180,25/1,50000\n") == 500                      # floor
    monkeypatch.setattr(burn, "hw_bitrate_k", lambda v: 23000)
    assert burn._encoder_args(18, "videotoolbox", None, "v.mp4")[-1] == "23000k"



def test_last_ffmpeg_error_is_captured(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert burn.call_ffmpeg("-i", str(bad), str(tmp_path / "o.mp4")) != 0
    assert "Invalid data" in burn.last_ffmpeg_error()
    assert burn.call_ffmpeg("-f", "lavfi", "-i", "color=s=16x16:d=0.1", "-frames:v", "1",
                        str(tmp_path / "ok.png")) == 0
    assert burn.last_ffmpeg_error() == ""                                   # reset on success


def test_fonts_installed_matches_file_stems():
    stems = {"cairo-regular", "geezapro", "notosansanatolian", "trado", "arial"}
    assert burn.fonts_installed(burn.ARABIC_FONTS, stems) == ["Cairo", "Geeza Pro", "Traditional Arabic"]
    assert burn.fonts_installed(burn.LATIN_FONTS, stems) == ["Arial"]   # "Sana" ≠ NotoSans…


@pytest.mark.parametrize("family", burn.BUNDLED_FONTS)
def test_bundled_fonts_are_picked_by_libass(tmp_path, family):
    if not burn.has_libass():
        pytest.skip("ffmpeg with libass needed")
    srt, ass = tmp_path / "a.srt", tmp_path / "a.ass"
    srt.write_text("1\n00:00:00,000 --> 00:00:05,000\nمرحبا\n", encoding="utf-8")
    burn.srt_to_ass(srt, ass, {"font": family})
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "debug", "-f", "lavfi", "-i",
                        "color=black:s=320x180:d=1", "-vf", burn.ass_filter_expr(ass),
                        "-frames:v", "1", "-f", "null", "-"], capture_output=True, text=True)
    picked = [ln for ln in r.stderr.splitlines() if "fontselect:" in ln]
    assert picked and f"-> {family}-" in picked[0], picked   # not a fallback font
