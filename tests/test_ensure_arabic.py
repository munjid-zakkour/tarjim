"""--ensure-arabic: existing ar -> nothing; captions -> translate; none -> Whisper."""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

import pytest
from typer.testing import CliRunner

import tarjim.core.subs as subs_mod
import tarjim.core.transcribe as tr
from tarjim.core.orchestrator import Orchestrator
from tarjim.engines.base import EngineResult
from tarjim.engines.ytdlp import YtDlpEngine
from tarjim.store import Store

_SRT = "1\n00:00:00,200 --> 00:00:01,500\nhello\n"


def _setup(tmp_path, monkeypatch, sidecars=(), whisper_lang="en", translate_ok=True):
    video = tmp_path / "clip [z9].mp4"
    video.write_bytes(b"\0")
    for lang in sidecars:
        (tmp_path / f"clip [z9].{lang}.srt").write_text(_SRT, encoding="utf-8")
    calls = {"whisper": 0, "translate": []}

    def fake_whisper(media, out_dir, model=None, lang=None, cancel=None):
        calls["whisper"] += 1
        p = Path(out_dir) / "whisper_out.srt"
        p.write_text(_SRT, encoding="utf-8")
        return p, whisper_lang

    def fake_translate(src, out, frm, to, cancel=None):
        calls["translate"].append((Path(src).name, frm, to))
        if translate_ok:
            Path(out).write_text(_SRT, encoding="utf-8")
        return translate_ok

    monkeypatch.setattr(tr, "whisper_cpp", fake_whisper)
    monkeypatch.setattr(subs_mod, "translate_file", fake_translate)

    class Eng:
        name = "fake"
        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            calls["opts"] = opts
            return EngineResult(ok=True, files=[str(video)])

    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    return orch, calls


def _run(orch, opts):
    job = orch.run(orch.add("https://x.com/v"), opts)
    return job, [Path(f).name for f in job.files]


def test_existing_arabic_is_left_alone(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, sidecars=("ar", "en"))
    job, files = _run(orch, {"ensure_arabic": True})
    assert job.state.value == "completed"                        # nothing generated, only listed
    assert files == ["clip [z9].mp4", "clip [z9].ar.srt", "clip [z9].en.srt"]
    assert calls["whisper"] == 0 and calls["translate"] == []


def test_captions_are_translated_without_whisper(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, sidecars=("fr", "en"))
    job, files = _run(orch, {"ensure_arabic": True})
    assert calls["whisper"] == 0
    assert calls["translate"] == [("clip [z9].en.srt", "en", "ar")]   # English preferred
    assert "clip [z9].ar.srt" in files and not job.error


def test_no_subs_whisper_then_translate_keeps_original(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, whisper_lang="de")
    job, files = _run(orch, {"ensure_arabic": True})
    assert calls["whisper"] == 1
    assert calls["translate"] == [("clip [z9].de.srt", "de", "ar")]
    assert files[1:] == ["clip [z9].ar.srt", "clip [z9].de.srt"]      # Arabic first, original kept


def test_whisper_detects_arabic_no_translation(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, whisper_lang="ar")
    job, files = _run(orch, {"ensure_arabic": True})
    assert calls["translate"] == [] and files[1:] == ["clip [z9].ar.srt"]


def test_translation_missing_degrades_with_warning(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, sidecars=("en",), translate_ok=False)
    job, files = _run(orch, {"ensure_arabic": True})
    assert job.state.value == "completed"
    assert "tarjim[translate]" in job.error and "clip [z9].ar.srt" not in files


def test_whisper_missing_degrades_with_warning(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(tr, "whisper_cpp",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("whisper-cli is not installed")))
    job, _ = _run(orch, {"ensure_arabic": True})
    assert job.state.value == "completed" and "whisper-cli" in job.error


def test_config_default_and_explicit_off(tmp_path, monkeypatch):
    orch, calls = _setup(tmp_path, monkeypatch, sidecars=("en",))
    _run(orch, {})
    assert calls["opts"]["ensure_arabic"] is False and calls["translate"] == []   # default off
    orch.store.set_setting("ensure_arabic", "on")
    _run(orch, {"ensure_arabic": False})
    assert calls["translate"] == []                                              # explicit off wins
    _run(orch, {})
    assert calls["opts"]["ensure_arabic"] is True and len(calls["translate"]) == 1


def test_ytdlp_fetches_srt_sidecars_for_ensure_arabic():
    a = YtDlpEngine()._build("https://x.com/v", "/tmp/out", {"ensure_arabic": True})[0]
    assert "--write-subs" in a and a[a.index("--convert-subs") + 1] == "srt"
    assert a[a.index("--sub-langs") + 1] == "ar.*,en.*"
    b = YtDlpEngine()._build("https://x.com/v", "/tmp/out", {"ensure_arabic": True, "embed_subs": True})[0]
    assert "--embed-subs" in b and "--write-subs" in b                 # soft track still embedded


def test_translate_file_survives_spacy_sys_exit(tmp_path, monkeypatch):
    class Tr:
        def translate(self, text):
            raise SystemExit(1)   # what argos' spaCy downloader does under PEP 668

    mod = types.ModuleType("argostranslate.translate")
    mod.get_translation_from_codes = lambda f, t: Tr()
    monkeypatch.setitem(sys.modules, "argostranslate", types.ModuleType("argostranslate"))
    monkeypatch.setitem(sys.modules, "argostranslate.translate", mod)
    src = tmp_path / "a.srt"
    src.write_text(_SRT, encoding="utf-8")
    assert subs_mod.translate_file(src, tmp_path / "b.srt", "en", "ar") is False


def test_whisper_cpp_parses_detected_language(tmp_path, monkeypatch):
    import tarjim.core.burn as burn

    media = tmp_path / "v.mp4"
    media.write_bytes(b"\0")
    model = tmp_path / "m.bin"
    model.write_bytes(b"\0")
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        Path(cmd[cmd.index("-of") + 1] + ".srt").write_text(_SRT, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "whisper_full: auto-detected language: fr (p = 0.9)")

    monkeypatch.setattr(tr.shutil, "which", lambda b: "/bin/whisper-cli" if b == "whisper-cli" else None)
    monkeypatch.setattr(burn, "call_ffmpeg", lambda *a, **k: 0)
    monkeypatch.setattr(tr, "run_until", lambda cmd, cancel=None, **kw: fake_run(cmd))
    srt, lang = tr.whisper_cpp(media, tmp_path, model=str(model))
    assert lang == "fr" and srt.is_file()
    assert seen["cmd"][seen["cmd"].index("-l") + 1] == "auto"


def test_whisper_cpp_missing_binary_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(tr.shutil, "which", lambda b: None)
    with pytest.raises(RuntimeError, match="brew install whisper-cpp"):
        tr.whisper_cpp(tmp_path / "v.mp4", tmp_path)


def test_cli_config_roundtrip(tmp_path, monkeypatch):
    from tarjim import cli

    db = tmp_path / "t.db"
    monkeypatch.setattr(cli, "_store", lambda: Store(db))
    r = CliRunner()
    assert r.invoke(cli.app, ["config", "ensure_arabic"]).output.strip() == "off"
    assert r.invoke(cli.app, ["config", "ensure_arabic", "on"]).exit_code == 0
    assert r.invoke(cli.app, ["config", "ensure_arabic"]).output.strip() == "on"
    assert r.invoke(cli.app, ["config", "ensure_arabic", "maybe"]).exit_code == 2
    assert r.invoke(cli.app, ["config", "nope"]).exit_code == 2


def test_web_checkbox_follows_default_and_sends_choice(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server

    db = tmp_path / "t.db"
    with Store(db) as st:
        st.set_setting("ensure_arabic", "on")
    seen = {}
    monkeypatch.setattr(server.Orchestrator, "run",
                        lambda self, job, opts, **kw: seen.update(opts=opts))
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    c = TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=db),
                   base_url="http://127.0.0.1:8770")
    assert 'id="ar" type="checkbox" checked' in c.get("/?token=t").text
    assert "o.ensure_arabic = $('ar').checked" in c.get("/app.js").text
    h = {"X-Tarjim-Token": "t"}
    c.post("/api/jobs", json={"url": "https://x.com/v", "ensure_arabic": False}, headers=h)
    assert seen["opts"]["ensure_arabic"] is False
    c.post("/api/jobs", json={"url": "https://x.com/v", "ensure_arabic": True}, headers=h)
    assert seen["opts"]["ensure_arabic"] is True


def test_external_foreign_file_is_translated_not_whispered(tmp_path, monkeypatch):
    """A foreign --sub-file (no LANG=) is placed before generation and translated to Arabic:
    it is neither mistaken for the Arabic track nor ignored in favour of Whisper."""
    orch, calls = _setup(tmp_path, monkeypatch)
    ext = tmp_path / "given.srt"
    ext.write_text("1\n00:00:00,200 --> 00:00:01,500\nJe ne sais pas ce que vous voulez.\n",
                   encoding="utf-8")
    job, files = _run(orch, {"ensure_arabic": True, "sub_file": [str(ext)]})
    assert calls["whisper"] == 0
    assert calls["translate"] == [("clip [z9].fr.srt", "fr", "ar")]
    assert "clip [z9].ar.srt" in files and "clip [z9].fr.srt" in files
    assert job.state.value == "completed" and not job.error
