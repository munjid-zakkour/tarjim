"""`tarjim preview`: one real frame with the subtitle on it, else a style card."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

import tarjim.cli as cli  # noqa: E402
from tarjim.core import burn, ytdlp_info  # noqa: E402
from tarjim.store import Store  # noqa: E402

URL = "https://video.example/watch"
SRT = "1\n00:00:00,000 --> 00:00:02,000\n{}\n"


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_store", lambda: Store(tmp_path / "t.db"))
    monkeypatch.chdir(tmp_path)

    def invoke(*args, code=0):
        r = CliRunner().invoke(cli.app, [str(a) for a in args])
        assert r.exit_code == code, (r.output, r.exception)
        return r.output
    return invoke


def test_preview_uses_the_longest_line_or_falls_back_to_a_card(run, tmp_path, monkeypatch):
    srt = tmp_path / "v.ar.srt"
    srt.write_text(SRT.format("قصير") + "\n2\n00:00:10,000 --> 00:00:12,000\nسطر أطول بكثير\n", encoding="utf-8")
    monkeypatch.setattr(ytdlp_info, "ytdlp_fetch_subs", lambda *a: {"ar": srt})
    monkeypatch.setattr(ytdlp_info, "ytdlp_media_url", lambda *a: "https://cdn.example/v")
    seen = []
    monkeypatch.setattr(burn, "render_frame", lambda media, at, *a: not seen.append(at))
    assert json.loads(run("preview", URL, "--json"))["kind"] == "frame" and seen == [11.0]
    monkeypatch.setattr(burn, "render_frame", lambda *a: False)
    monkeypatch.setattr(burn, "render_style_card", lambda *a, **k: True)
    assert "style card" in run("preview", URL) and "stylecard.png" in run("stylecard")
    monkeypatch.setattr(burn, "render_style_card", lambda *a, **k: False)
    run("preview", URL, code=1)
    run("stylecard", code=1)
