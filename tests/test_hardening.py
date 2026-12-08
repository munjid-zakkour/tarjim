"""Hardening: ASS style fields can't be injected, web inputs are allowlisted/clamped,
remote subtitle files are size-capped."""
from __future__ import annotations

import io

import pytest

from tarjim.core import burn


def test_font_cannot_break_ass_style_line():
    st = {**burn.DEFAULT_STYLE, "font": "Evil,999\n[Events]\nDialogue: x"}
    line = burn._style_line("Default", st, 24, 2, 20)
    assert "\n" not in line and line.count(",") == burn._style_line(
        "Default", burn.DEFAULT_STYLE, 24, 2, 20).count(",")


def test_web_cookies_allowlist_and_style_clamp():
    pytest.importorskip("fastapi")
    from tarjim.api.server import _opts_from
    assert _opts_from({"cookies": "firefox:work"})["cookies"] == "firefox:work"
    for bad in ("firefox:/etc/passwd", "../x", "chrome::container"):
        assert "cookies" not in _opts_from({"cookies": bad})
    st = _opts_from({"sub_size": "100000", "sub_margin": "-5", "sub_outline": "1e9"})["sub_style"]
    assert st["font_size"] == 200 and st["margin_v"] == 0 and st["outline"] == 20.0


def test_remote_sub_file_is_size_capped(tmp_path, monkeypatch):
    import urllib.request

    from tarjim.core import subtitle_steps as o

    class Big(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(o, "_MAX_SUB_BYTES", 10)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Big(b"x" * 100))
    assert o.load_sub_file("ar=https://example.com/s.srt", str(tmp_path)) is None
