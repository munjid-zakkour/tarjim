"""Bilingual subtitle merge — SRT parse/merge/format (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.subs import (  # noqa: E402
    Cue,
    clean_cues,
    clean_file,
    format_srt,
    merge_cues,
    merge_files,
    parse_srt,
    shift_cues,
    shift_file,
    translate_file,
)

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


def test_clean_cues_drops_sound_and_tags():
    cues = [Cue(0, 1000, "[Music]"), Cue(1000, 2000, "<i>مرحبا</i>  بالعالم"),
            Cue(2000, 3000, "(تصفيق)")]
    cleaned = clean_cues(cues)
    assert [c.text for c in cleaned] == ["مرحبا بالعالم"]   # sound cues gone, tags stripped



def test_clean_keeps_brackets_that_are_content():
    """Only sound annotations go; (2020), honorifics and asides stay (vidsub review B4)."""
    texts = ["(Applause)", "(موسيقى هادئة)", "(LAUGHS) Hi there", "Hello [inaudible] world",
             "Born in (2020) here", "قال (صلى الله عليه وسلم) كذا", "(صلى الله عليه وسلم)",
             "price (in dollars) is", "(ﷺ)", "قال\n(عليه السلام)", "(رضي الله عنه)"]
    got = {c.text for c in clean_cues([Cue(i * 1000, i * 1000 + 900, t)
                                       for i, t in enumerate(texts)])}
    assert got == {"Hi there", "Hello world", "Born in (2020) here",
                   "قال (صلى الله عليه وسلم) كذا", "(صلى الله عليه وسلم)", "price (in dollars) is",
                   "(ﷺ)", "قال (عليه السلام)", "(رضي الله عنه)"}         # honorifics stay

def test_shift_cues_negative_drops_underflow():
    cues = [Cue(500, 1500, "a"), Cue(3000, 4000, "b")]
    shifted = shift_cues(cues, -2000)
    assert len(shifted) == 1 and shifted[0].text == "b"      # first cue pushed before 0
    assert shifted[0].start == 1000 and shifted[0].end == 2000


def test_clean_and_shift_file_in_place(tmp_path):
    p = tmp_path / "s.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:02,000\n[Music]\n\n"
                 "2\n00:00:03,000 --> 00:00:04,000\nHi\n", encoding="utf-8")
    assert clean_file(p) == 1                                # one sound cue removed
    assert shift_file(p, 1.0) is True
    cues = parse_srt(p.read_text(encoding="utf-8"))
    assert len(cues) == 1 and cues[0].start == 4000          # 3s + 1s shift


def test_translate_file_graceful_without_model(tmp_path):
    # argostranslate (or the language pair) is absent in CI -> no-op, no crash.
    src, out = tmp_path / "s.srt", tmp_path / "o.srt"
    src.write_text(AR, encoding="utf-8")
    assert translate_file(src, out, "ar", "zz") is False
    assert not out.exists()
