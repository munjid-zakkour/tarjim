"""Hybrid subtitle translation: Claude batches are validated cue-by-cue, failures
shrink then fall back to Argos, nothing half-translated is ever written."""
from __future__ import annotations

import json
import types
from pathlib import Path

import pytest

import tarjim.core.translate as tr
from tarjim.core import subs as subs_mod

anthropic = pytest.importorskip("anthropic")


class _Resp:
    def __init__(self, cues, stop="end_turn"):
        self.stop_reason = stop
        self.content = [types.SimpleNamespace(type="text", text=json.dumps({"cues": cues}))]


class _Client:
    """Fake anthropic client: `reply(payload)` returns cues or raises."""

    def __init__(self, reply):
        self.calls = []
        create = self._create
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
        self.reply = reply

    def _create(self, **kw):
        payload = json.loads(kw["messages"][0]["content"])
        self.calls.append({"payload": payload, **{k: kw.get(k) for k in ("model", "fallbacks", "betas", "cache_control")}})
        return self.reply(payload)


def _use(monkeypatch, reply, argos=None):
    client = _Client(reply)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(anthropic, "Anthropic", lambda: client)
    monkeypatch.setattr(tr, "_argos_translator", lambda s, t: argos)
    return client


def _echo(payload):
    return _Resp([{"id": c["id"], "text": f"<{c['text']}>"} for c in payload["cues"]])


def test_claude_translates_in_batches_with_context(monkeypatch):
    client = _use(monkeypatch, _echo)
    texts = [f"line {i}" for i in range(45)]
    out, engine = tr.translate_texts(texts, "en-orig", "fr")
    assert engine == "claude" and out == [f"<line {i}>" for i in range(45)]
    assert [len(c["payload"]["cues"]) for c in client.calls] == [40, 5]
    assert client.calls[1]["payload"]["context"] == ["line 37", "line 38", "line 39"]
    assert client.calls[0]["fallbacks"] == "default" and client.calls[0]["model"] == tr.MODEL


def test_batches_after_the_first_run_in_parallel(monkeypatch):
    import threading
    import time

    live = {"now": 0, "max": 0}
    lock = threading.Lock()

    def slow(payload):
        with lock:
            live["now"] += 1
            live["max"] = max(live["max"], live["now"])
        time.sleep(0.1)
        with lock:
            live["now"] -= 1
        return _echo(payload)

    client = _use(monkeypatch, slow)
    texts = [f"line {i}" for i in range(200)]                 # 5 batches
    out, _ = tr.translate_texts(texts, "en", "fr")
    assert out == [f"<line {i}>" for i in range(200)]          # order kept
    assert live["max"] == tr.WORKERS
    assert client.calls[0]["payload"]["cues"][0]["id"] == 0    # the first batch went alone
    assert all(c["cache_control"] is None for c in client.calls)   # no write-only cache


def test_missing_cue_rejects_batch_then_smaller_retry(monkeypatch):
    def flaky(payload):
        cues = payload["cues"]
        if len(cues) > 10:                       # drops a cue on big batches
            cues = cues[:-1]
        return _Resp([{"id": c["id"], "text": "ok"} for c in cues])
    client = _use(monkeypatch, flaky)
    out, engine = tr.translate_texts([f"t{i}" for i in range(20)], "en", "de")
    assert out == ["ok"] * 20 and engine == "claude"
    assert [len(c["payload"]["cues"]) for c in client.calls] == [20, 10, 10]


def test_refusal_and_auth_error_fall_back_to_argos(monkeypatch):
    argos = types.SimpleNamespace(translate=lambda t: t.upper())
    _use(monkeypatch, lambda p: _Resp([], stop="refusal"), argos=argos)
    assert tr.translate_texts(["a", "b"], "en", "es") == (["A", "B"], "claude+argos")

    def denied(payload):
        raise anthropic.AuthenticationError("bad key", response=_http(401), body=None)
    client = _use(monkeypatch, denied, argos=argos)
    assert tr.translate_texts(["x"] * 50, "en", "es")[0] == ["X"] * 50
    assert len(client.calls) == 1                # fatal: no retry storm


def _http(code):
    import httpx
    return httpx.Response(code, request=httpx.Request("POST", "https://api.anthropic.com"))


def test_untranslatable_cue_keeps_its_source_text(monkeypatch, tmp_path):
    """One stubborn cue must not cost the whole file: it keeps its original text."""
    argos = types.SimpleNamespace(translate=lambda t: "" if t == "b" else t.upper())
    _use(monkeypatch, lambda p: _Resp([], stop="max_tokens"), argos=argos)
    assert tr.translate_texts(["a", "b"], "en", "fr")[0] == ["A", "b"]
    src = tmp_path / "v.en.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\na\n\n2\n00:00:03,000 --> 00:00:04,000\nb\n",
                   encoding="utf-8")
    assert subs_mod.translate_file(src, tmp_path / "v.fr.srt", "en", "fr") is True
    assert "A" in (tmp_path / "v.fr.srt").read_text(encoding="utf-8")


def test_nothing_translated_still_fails(monkeypatch, tmp_path):
    argos = types.SimpleNamespace(translate=lambda t: "")
    _use(monkeypatch, lambda p: _Resp([], stop="max_tokens"), argos=argos)
    assert tr.translate_texts(["a", "b"], "en", "fr")[0] is None


def test_arabic_output_is_finished(monkeypatch, tmp_path):
    _use(monkeypatch, lambda p: _Resp([{"id": c["id"], "text": "كم عمرك ? عمري ٣٠ , تقريبا"}
                                       for c in p["cues"]]))
    src = tmp_path / "v.en.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,500\nHow old are you?\n", encoding="utf-8")
    assert subs_mod.translate_file(src, tmp_path / "v.ar.srt", "en", "ar")
    out = (tmp_path / "v.ar.srt").read_text(encoding="utf-8")
    assert "00:00:01,000 --> 00:00:02,500" in out and "كم عمرك؟ عمري 30، تقريبا" in out


def test_argos_only_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(tr, "_argos_translator", lambda s, t: types.SimpleNamespace(translate=str.title))
    assert tr.engine_name() == "argos"
    assert tr.translate_texts(["hello", "", "world"], "en", "fr") == (["Hello", "", "World"], "argos")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("TARJIM_TRANSLATOR", "argos")
    assert tr.engine_name() == "argos"


def test_long_lines_wrap_to_two():
    text = tr._finish("word " * 30, "en")
    assert text.count("\n") == 1 and all(len(x) <= 80 for x in text.split("\n"))


# ----------------------------------------------------------- generation flow ----
def test_gen_langs_translates_each_missing_language(tmp_path, monkeypatch):
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store
    video = tmp_path / "c.mp4"
    video.write_bytes(b"\0")
    (tmp_path / "c.en.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n", encoding="utf-8")
    (tmp_path / "c.tr.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nselam\n", encoding="utf-8")
    seen = []

    def fake_translate(src, out, frm, to, cancel=None):
        seen.append((Path(src).name, to))
        if to == "zz":
            return False
        Path(out).write_text("1\n00:00:01,000 --> 00:00:02,000\nx\n", encoding="utf-8")
        return True
    monkeypatch.setattr(subs_mod, "translate_file", fake_translate)

    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[str(video)])
    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    job = orch.run(orch.add("https://x.com/v"),
                   {"ensure_arabic": True, "gen_langs": "fr,tr,zz,../x,EN"})
    assert seen == [("c.en.srt", "ar"), ("c.en.srt", "fr"), ("c.en.srt", "zz")]   # tr/en exist
    assert [Path(f).name for f in job.files] == ["c.mp4", "c.ar.srt", "c.fr.srt",
                                                 "c.en.srt", "c.tr.srt"]   # existing ones listed
    assert job.state.value == "completed" and "no zz subtitles" in job.error


def test_cli_and_web_validate_gen_langs():
    from typer.testing import CliRunner

    from tarjim import cli
    res = CliRunner().invoke(cli.app, ["get", "https://e.com/v", "--gen-langs", "fr,../x", "--dry-run"])
    assert res.exit_code != 0 and "language code" in res.output
    pytest.importorskip("fastapi")
    from tarjim.api.server import _opts_from
    assert _opts_from({"gen_langs": "FR, tr"})["gen_langs"] == "fr,tr"
    assert "gen_langs" not in _opts_from({"gen_langs": "fr;rm"})
