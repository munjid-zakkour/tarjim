"""Per-track placement: inside the video (soft), burned, .srt file, or not at all."""
from __future__ import annotations

from pathlib import Path

import tarjim.core.burn as burn
from tarjim.api.server import _opts_from
from tarjim.core.orchestrator import Orchestrator
from tarjim.engines.base import EngineResult
from tarjim.store import Store

_SRT = "1\n00:00:01,000 --> 00:00:02,000\nhi\n"


def test_web_tracks_map_to_placement_options():
    o = _opts_from({"tracks": [
        {"lang": "ar", "place": "both"}, {"lang": "en", "auto": True, "place": "soft"},
        {"lang": "fr", "place": "burn"}, {"lang": "de", "place": "file"},
        {"lang": "-x", "place": "soft"}, {"lang": "es", "place": "nowhere"}]})
    assert o["sub_langs"] == "ar,en,fr,de" and o["auto_subs"] is True
    assert o["soft_langs"] == ["ar", "en"] and o["embed_subs"] is True
    assert o["file_langs"] == ["ar", "de"] and o["burn"] is True and o["burn_lang"] == "fr"


def test_web_two_burned_tracks_make_a_dual_burn():
    o = _opts_from({"tracks": [{"lang": "ar", "place": "burn"}, {"lang": "en", "place": "burn"}]})
    assert o["dual_burn"] == "ar+en" and o["file_langs"] == [] and "embed_subs" not in o


def _run(tmp_path, monkeypatch, opts):
    video = tmp_path / "v [id].mp4"
    video.write_bytes(b"\0")
    for lang in ("ar", "en", "fr"):
        (tmp_path / f"v [id].{lang}.srt").write_text(_SRT, encoding="utf-8")
    (tmp_path / "v [id] other.ar.srt").write_text(_SRT, encoding="utf-8")   # another video's file
    seen = {}
    monkeypatch.setattr(burn, "mux_subs", lambda v, tracks: seen.update(
        soft=[lang for lang, _ in tracks]) or True)
    monkeypatch.setattr(burn, "burn_subtitles", lambda v, p, out, **kw: (
        seen.update(burn=Path(p).name) or Path(out).write_bytes(b"\0") or True))

    class Eng:
        name = "fake"

        def download(self, url, out_dir, o, on_progress=None, cancel=None):
            seen["engine_opts"] = o
            return EngineResult(ok=True, files=[str(video)])

    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    job = orch.run(orch.add("https://x.com/v"), opts)
    return job, seen


def test_soft_only_some_tracks_and_drop_other_files(tmp_path, monkeypatch):
    job, seen = _run(tmp_path, monkeypatch, {"embed_subs": True, "soft_langs": ["ar", "en"],
                                             "file_langs": ["en"]})
    assert seen["engine_opts"]["_self_mux"] is True
    assert seen["soft"] == ["ar", "en"]
    left = sorted(p.name for p in tmp_path.glob("*.srt"))
    assert left == ["v [id] other.ar.srt", "v [id].en.srt"]          # only the kept file (+ unrelated)
    assert not any(f.endswith(".ar.srt") and "other" not in f for f in job.files)


def test_burning_keeps_every_srt_beside_the_one_video(tmp_path, monkeypatch):
    job, seen = _run(tmp_path, monkeypatch, {"embed_subs": True, "soft_langs": ["ar", "en"],
                                             "file_langs": ["en"], "burn": True, "burn_lang": "fr"})
    assert seen["burn"] == "v [id].fr.srt"
    # the burned copy (no subtitle tracks) replaced the download: no .srt is dropped
    assert sorted(p.name for p in tmp_path.glob("*.mp4")) == ["v [id].mp4"]
    assert len(list(tmp_path.glob("v [[]id].*.srt"))) == 3 and job.opts["burned_only"]


def test_default_keeps_every_file(tmp_path, monkeypatch):
    _run(tmp_path, monkeypatch, {"embed_subs": True, "soft_langs": ["ar"]})
    assert len(list(tmp_path.glob("v [[]id].*.srt"))) == 3


def test_cli_soft_and_srt_langs():
    import typer.main

    from tarjim import cli

    class S:
        def get_setting(self, k, d=None):
            return d

    cmd = typer.main.get_command(cli.app).commands["get"]
    p = cmd.make_context("get", ["https://e.com/v", "--soft-langs", "ar,en", "--srt-langs", "none"]).params
    o = cli._build_opts(p, S())
    assert o["embed_subs"] is True and o["soft_langs"] == "ar,en" and o["file_langs"] == []
    p = cmd.make_context("get", ["https://e.com/v", "--srt-langs", "ar"]).params
    assert cli._build_opts(p, S())["file_langs"] == ["ar"]


def test_windows_1256_and_utf16_subtitles_are_read_and_converted(tmp_path):
    """Arabic SRTs from older Windows tools are Windows-1256 (or UTF-16): they used to
    turn into U+FFFD boxes. They are read correctly and rewritten as UTF-8."""
    from tarjim.core import subs
    text = "1\r\n00:00:01,000 --> 00:00:02,000\r\nمرحبا بالعالم، café\r\n"
    for enc in ("cp1256", "utf-16", "utf-8-sig"):
        p = tmp_path / f"x.{enc}.srt"
        p.write_bytes(text.encode(enc))
        assert subs.parse_srt(subs.read_sub(p))[0].text == "مرحبا بالعالم، café"
        subs.western_digits_file(p)
        assert p.read_bytes().decode("utf-8") == text



def test_single_byte_subtitles_decode_by_track_language(tmp_path):
    """No UTF-8 and no BOM: the track's language picks the Windows code page."""
    from tarjim.core import subs
    cases = {"ru": "Привет, мир", "tr": "Günaydın, şöyle", "el": "Καλημέρα", "pl": "Zażółć gęślą",
             "ar": "مرحبا بالعالم", "fr": "Ça va très bien"}
    for lang, line in cases.items():
        p = tmp_path / f"m.{lang}.srt"
        p.write_bytes(f"1\n00:00:01,000 --> 00:00:02,000\n{line}\n".encode(subs._CODEPAGE.get(lang, "cp1256")))
        assert subs.parse_srt(subs.read_sub(p))[0].text == line, lang
        subs.western_digits_file(p)                                   # rewritten as UTF-8
        assert line in p.read_bytes().decode("utf-8")
    unknown = tmp_path / "m.srt"                                        # no language: Arabic default
    unknown.write_bytes("1\n00:00:01,000 --> 00:00:02,000\nمرحبا\n".encode("cp1256"))
    assert "مرحبا" in subs.read_sub(unknown)


def test_failed_burn_keeps_every_srt(tmp_path, monkeypatch):
    """If the burn fails, the .srt files are the only copy of those subtitles: keep them."""
    monkeypatch.setattr(burn, "last_ffmpeg_error", lambda: "boom")
    video = tmp_path / "v [id].mp4"
    video.write_bytes(b"\0")
    for lang in ("ar", "en"):
        (tmp_path / f"v [id].{lang}.srt").write_text(_SRT, encoding="utf-8")
    monkeypatch.setattr(burn, "burn_subtitles", lambda *a, **kw: False)

    class Eng:
        name = "fake"

        def download(self, url, out_dir, o, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[str(video)])

    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    job = orch.run(orch.add("https://x.com/v"), {"burn": True, "file_langs": []})
    assert "burning failed" in job.error
    assert len(list(tmp_path.glob("*.srt"))) == 2


def test_unexpected_error_fails_the_job_instead_of_leaving_it_running(tmp_path):
    from tarjim.core.job import JobState

    class Eng:
        name = "fake"

        def download(self, *a, **kw):
            raise ValueError("engine bug")

    st = Store(":memory:")
    orch = Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    job = orch.run(orch.add("https://x.com/v"), {})
    assert job.state == JobState.FAILED and "engine bug" in job.error
    assert st.get(job.id).state == JobState.FAILED


def test_clip_fits_subtitles_to_the_cut(tmp_path):
    from tarjim.core.subs import clip_file, clip_range, parse_srt, read_sub

    assert clip_range("1:02:30-1:05:00") == (3750, 3900) and clip_range("90-120") == (90, 120)
    srt = tmp_path / "v.ar.srt"
    srt.write_text("1\n00:00:05,000 --> 00:00:08,000\nقبل\n\n"
                   "2\n00:00:29,000 --> 00:00:32,000\nعلى الحد\n\n"
                   "3\n00:00:40,000 --> 00:00:42,000\nداخل\n\n"
                   "4\n00:00:59,000 --> 00:01:05,000\nعند النهاية\n\n"
                   "5\n00:01:10,000 --> 00:01:12,000\nبعد\n", encoding="utf-8")
    assert clip_file(srt, "0:30-1:00")
    cues = [(c.start, c.end, c.text) for c in parse_srt(read_sub(srt))]
    assert cues == [(0, 2000, "على الحد"), (10000, 12000, "داخل"), (29000, 30000, "عند النهاية")]


def test_clipped_download_shifts_only_fresh_sidecars(tmp_path):
    import os

    from tarjim.core.subs import parse_srt, read_sub

    video = tmp_path / "v.mp4"
    video.write_bytes(b"\0")
    old = tmp_path / "v.en.srt"           # fitted on an earlier run: must not move again
    old.write_text("1\n00:00:02,000 --> 00:00:03,000\nold\n", encoding="utf-8")
    os.utime(old, (1, 1))

    class Eng:
        name = "fake"

        def download(self, url, out_dir, o, on_progress=None, cancel=None):
            (tmp_path / "v.ar.srt").write_text("1\n00:01:40,000 --> 00:01:41,000\nnew\n",
                                               encoding="utf-8")
            return EngineResult(ok=True, files=[str(video)])

    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    orch.run(orch.add("https://x.com/v"), {"clip": "90-120"})
    assert parse_srt(read_sub(tmp_path / "v.ar.srt"))[0].start == 10_000
    assert parse_srt(read_sub(old))[0].start == 2000
