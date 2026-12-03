"""Subtitle colour conversion + Arabic text normalization (pure, no ffmpeg)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core import subs  # noqa: E402
from tarjim.core.burn import ass_colour  # noqa: E402


def test_ass_colour_hex_name_and_passthrough():
    assert ass_colour("#FF0000") == "&H000000FF"      # RGB red -> ASS BGR
    assert ass_colour("white") == "&H00FFFFFF"
    assert ass_colour("00FF00") == "&H0000FF00"
    assert ass_colour("&H0012AB34") == "&H0012AB34"   # already ASS -> unchanged
    assert ass_colour("not-a-colour") == "&H00FFFFFF"  # falls back to default primary


def test_arabic_digits_and_normalize():
    assert subs.to_arabic_digits("2024") == "٢٠٢٤"
    assert subs.normalize_arabic("أهلاً") == "اهلا"          # alef unified, tashkeel dropped
    assert subs.normalize_arabic("الــعــربية") == "العربية"  # tatweel removed


def test_transform_file_applies_both(tmp_path):
    p = tmp_path / "s.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:02,000\nأهلاً 2024\n", encoding="utf-8")
    assert subs.transform_file(p, normalize=True, digits=True)
    t = p.read_text(encoding="utf-8")
    assert "اهلا" in t and "٢٠٢٤" in t
