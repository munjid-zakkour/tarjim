"""vidsub parity: --mode, --dual pairs, self-muxed soft tracks, shared options on
multi-item commands, numbering, kept job options, config keys and the URL shortcut."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import tarjim.core.batch as batch_mod
import tarjim.core.burn as burn
import tarjim.core.subscriptions as subs_mod
from tarjim import cli
from tarjim.core.batch import number_prefix
from tarjim.core.orchestrator import Orchestrator, needs_self_mux, parse_pairs
from tarjim.core.subs import normalize_arabic
from tarjim.engines.base import EngineResult
from tarjim.engines.ytdlp import YtDlpEngine
from tarjim.store import Store

runner = CliRunner()
_SRT = "1\n00:00:01,000 --> 00:00:02,000\nhi\n"


class _Settings:
    def __init__(self, **kv):
        self.kv = kv

    def get_setting(self, key, default=None):
        return self.kv.get(key, default)

    def get_preset(self, name):
        return None


def _opts(argv: list[str], **settings) -> dict:
    """Parse `get` flags the way the CLI does, without running anything."""
    import typer.main
    cmd = typer.main.get_command(cli.app).commands["get"]
    ctx = cmd.make_context("get", ["https://e.com/v", *argv])
    return cli._build_opts(ctx.params, _Settings(**settings))


@pytest.mark.parametrize("mode,expect", [
    ("soft", {"embed_subs": True}), ("hard", {"burn": True}),
    ("both", {"embed_subs": True, "burn": True}), ("auto", {"embed_subs": True, "auto_burn": True}),
])
def test_mode_maps_to_options(mode, expect):
    o = _opts(["-m", mode])
    assert all(o.get(k) == v for k, v in expect.items())
    if mode == "soft":
        assert "burn" not in o


def test_bad_mode_rejected():
    with pytest.raises(Exception, match="soft"):
        _opts(["-m", "sideways"])


def test_vidsub_aliases_and_hw():
    o = _opts(["-l", "ar,en", "-q", "720", "--hw", "--direct", "--dual", "ar+en,ar+fr",
               "--font", "Cairo", "--primary-colour", "yellow", "--shadow", "1",
               "--font-size-top", "18", "--outline-colour", "black", "-a", "--audio-format", "opus",
               "--sub-file", "ar=a.srt", "--sub-file", "en=b.srt"])
    assert o["sub_langs"] == "ar,en" and o["max_height"] == 720 and o["hwaccel"] == "auto"
    assert o["engine"] == "http" and o["dual"] == "ar+en,ar+fr" and o["audio_format"] == "opus"
    assert o["sub_file"] == ["ar=a.srt", "en=b.srt"] and o["burn"] is True
    st = o["sub_style"]
    assert st["font"] == "Cairo" and st["primary_colour"] == "&H0000FFFF" and st["shadow"] == 1.0
    assert st["font_size_top"] == 18 and st["outline_colour"] == "&H00000000"


def test_archive_and_default_preset_from_config():
    o = _opts([], archive="on", default_preset="whatsapp")
    assert o["archive"].endswith("archive.txt") and o["max_size"] == 64 and o["burn"] is True
    assert "archive" not in _opts(["--no-archive"], archive="on")
    assert _opts(["--crf", "30"], default_preset="whatsapp")["crf"] == 30   # flags win


def test_parse_pairs():
    assert parse_pairs("ar+en, ar+fr") == [("ar", "en"), ("ar", "fr")]
    assert parse_pairs(True) == [("ar", "en")] and parse_pairs(None) == [] and parse_pairs("ar") == []


def test_normalize_arabic_punctuation():
    assert normalize_arabic("مرحبا , كيف حالك ?") == "مرحبا، كيف حالك؟"
    assert normalize_arabic("العدد 1,000 ; تم") == "العدد 1,000؛ تم"      # digits' comma kept
    assert normalize_arabic("Hello, world?") == "Hello, world?"           # non-Arabic untouched


def test_engine_self_mux_writes_srt_only_and_extras():
    argv, _ = YtDlpEngine()._build("https://e.com/v", "/tmp", {
        "embed_subs": True, "_self_mux": True, "archive": "/a.txt", "audio_only": True,
        "audio_format": "flac", "name_prefix": "03 - "})
    assert "--write-subs" in argv and "--embed-subs" not in argv
    assert argv[argv.index("--download-archive") + 1] == "/a.txt"
    assert argv[argv.index("--audio-format") + 1] == "flac" and "--audio-quality" in argv
    assert any(a.endswith("03 - %(title)s [%(id)s].%(ext)s") for a in argv)


def test_needs_self_mux():
    assert needs_self_mux({"embed_subs": True, "clean_subs": True})
    assert not needs_self_mux({"embed_subs": True}) and not needs_self_mux({"clean_subs": True})


def _orch(tmp_path, files):
    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            self.opts = opts
            return EngineResult(ok=True, files=files)

    eng = Eng()
    return Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=eng, http=eng), eng


def test_soft_mode_muxes_processed_tracks_and_merged_pair(tmp_path, monkeypatch):
    video = tmp_path / "v [id].mp4"
    video.write_bytes(b"\0")
    for lang in ("en", "ar"):
        (tmp_path / f"v [id].{lang}.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n[Music] hi\n",
                                                     encoding="utf-8")
    muxed = {}
    monkeypatch.setattr(burn, "mux_subs", lambda v, tracks: muxed.update(
        langs=[lang for lang, _ in tracks],
        text=Path(tracks[0][1]).read_text(encoding="utf-8")) or True)
    orch, eng = _orch(tmp_path, [str(video)])
    job = orch.run(orch.add("https://x.com/v"), {"embed_subs": True, "clean_subs": True,
                                                 "dual": "ar+en"})
    assert eng.opts["_self_mux"] is True and job.state.value == "completed", job.error
    assert muxed["langs"] == ["ar", "en", "ar+en"] and "[Music]" not in muxed["text"]
    assert str(tmp_path / "v [id].ar+en.srt") in job.files
    assert "[Music]" in (tmp_path / "v [id].ar.srt").read_text(encoding="utf-8")  # sidecar intact
    assert job.opts["dual"] == "ar+en" and "_self_mux" not in job.opts


def test_resume_reuses_saved_options(tmp_path):
    orch, eng = _orch(tmp_path, [])
    job = orch.add("https://x.com/v")
    job.opts = {"max_height": 480, "proxy": "secret"}
    from tarjim.core.job import JobState
    job.state = JobState.PAUSED
    orch.store.save(job)
    assert orch.store.get(job.id).opts == {"max_height": 480, "proxy": "secret"}
    orch.resume_all({})
    assert eng.opts["max_height"] == 480
    assert "proxy" not in orch.store.get(job.id).opts      # secrets are not kept


def test_store_migrates_old_jobs_table(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, url TEXT NOT NULL, kind TEXT NOT NULL "
                "DEFAULT 'video', state TEXT NOT NULL, format_sel TEXT DEFAULT '', progress REAL "
                "DEFAULT 0, speed TEXT DEFAULT '', eta TEXT DEFAULT '', out_dir TEXT DEFAULT '', "
                "files_json TEXT DEFAULT '[]', engine TEXT DEFAULT 'yt-dlp', engine_cmd_redacted "
                "TEXT DEFAULT '', error TEXT DEFAULT '', created_at REAL NOT NULL, updated_at REAL "
                "NOT NULL)")
    con.execute("INSERT INTO jobs (id,url,state,created_at,updated_at) VALUES ('a','u','queued',1,1)")
    con.commit()
    con.close()
    with Store(db) as st:
        assert st.get("a").opts == {}


def test_number_prefix_width():
    assert number_prefix(0, 1, 9) == "01 - " and number_prefix(4, 98, 120) == "102 - "


def test_playlist_passes_get_options_and_numbering(monkeypatch):
    seen = {}
    monkeypatch.setattr(subs_mod, "ytdlp_list_entries", lambda url: [("1", "https://e.com/1")])
    monkeypatch.setattr(batch_mod, "download_many", lambda db, out, urls, opts=None, max_workers=3,
                        number_start=None: seen.update(opts=opts, n=number_start) or [])
    monkeypatch.setattr(cli, "_store", lambda: _Settings())
    res = runner.invoke(cli.app, ["playlist", "https://e.com/pl", "--number", "--start-number", "5",
                                  "-m", "hard", "-l", "ar", "--dual", "ar+en"])
    assert res.exit_code == 0, res.output
    assert seen["opts"]["burn"] is True and seen["opts"]["sub_langs"] == "ar"
    assert seen["opts"]["dual"] == "ar+en" and seen["n"] == 5


def test_url_shortcut(monkeypatch):
    called = {}
    monkeypatch.setattr(sys, "argv", ["tarjim", "https://e.com/v", "--dry-run"])
    monkeypatch.setattr(cli, "app", lambda: called.update(argv=list(sys.argv)))
    cli.main()
    assert called["argv"][1:3] == ["get", "https://e.com/v"]


def test_config_lists_and_validates(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.db")
    monkeypatch.setattr(cli, "_store", lambda: st)
    assert "notify = on" in runner.invoke(cli.app, ["config"]).output
    assert runner.invoke(cli.app, ["config", "default_preset", "nope"]).exit_code == 2
    assert runner.invoke(cli.app, ["config", "default_preset", "share"]).exit_code == 0
    assert st.get_setting("default_preset") == "share"


def test_no_auto_subs_flag_is_kept():
    assert _opts(["--no-auto-subs"])["auto_subs"] is False
    assert _opts(["--auto-subs"])["auto_subs"] is True
    assert "auto_subs" not in _opts([])                       # unset: the engine's default
