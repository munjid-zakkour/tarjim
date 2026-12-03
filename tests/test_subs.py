"""Bilingual subtitle merge — SRT parse/merge/format (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.subs import format_srt, merge_cues, merge_files, parse_srt  # noqa: E402

AR = """\
1
00:00:01,000 --> 00:00:04,000
مرحبا بالعالم

2
00:00:05,000 --> 00:00:07,000
سطر ثانٍ
"""

EN = """\
1
00:00:01,500 --> 00:00:03,500
Hello world

2
00:00:09,000 --> 00:00:10,000
No overlap here
"""


def test_parse_counts_and_times():
    cues = parse_srt(AR)
    assert len(cues) == 2
    assert cues[0].start == 1000 and cues[0].end == 4000
    assert cues[0].text == "مرحبا بالعالم"


def test_parse_tolerates_bom_and_crlf():
    cues = parse_srt("﻿1\r\n00:00:01,000 --> 00:00:02,000\r\nhi\r\n")
    assert len(cues) == 1 and cues[0].text == "hi"


def test_merge_stacks_overlapping_only():
    merged = merge_cues(parse_srt(AR), parse_srt(EN))
    assert len(merged) == 2                                   # primary timing count preserved
    assert merged[0].text == "مرحبا بالعالم\nHello world"     # overlaps → stacked
    assert merged[1].text == "سطر ثانٍ"                       # EN cue 2 doesn't overlap → omitted


def test_format_roundtrip():
    out = format_srt(parse_srt(AR))
    assert "00:00:01,000 --> 00:00:04,000" in out
    assert parse_srt(out) == parse_srt(AR)                    # idempotent through a round-trip


def test_merge_files(tmp_path):
    a, b, o = tmp_path / "a.srt", tmp_path / "b.srt", tmp_path / "out.srt"
    a.write_text(AR, encoding="utf-8")
    b.write_text(EN, encoding="utf-8")
    merge_files(str(a), str(b), str(o))
    assert "Hello world" in o.read_text(encoding="utf-8")


def test_merge_files_empty_primary_raises(tmp_path):
    a, b, o = tmp_path / "a.srt", tmp_path / "b.srt", tmp_path / "out.srt"
    a.write_text("not a subtitle", encoding="utf-8")
    b.write_text(EN, encoding="utf-8")
    with pytest.raises(ValueError):
        merge_files(str(a), str(b), str(o))
