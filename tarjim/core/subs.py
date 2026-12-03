"""Merge two subtitle tracks into one bilingual .srt (primary timing wins).

Stdlib-only SRT parse/format. shortcut: SRT in/out only (no WebVTT/ASS);
add a format sniffer if other inputs are ever needed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
_ARROW = re.compile(r"-->")


@dataclass
class Cue:
    start: int   # milliseconds
    end: int
    text: str


def _ms(h: str, m: str, s: str, frac: str) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0"))


def _fmt_ts(ms: int) -> str:
    ms = max(0, ms)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(text: str) -> list[Cue]:
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        ts_i = next((i for i, ln in enumerate(lines) if _ARROW.search(ln)), None)
        if ts_i is None:
            continue
        times = _TIME.findall(lines[ts_i])
        if len(times) < 2:
            continue
        body = "\n".join(lines[ts_i + 1:]).strip()
        if body:
            cues.append(Cue(_ms(*times[0]), _ms(*times[1]), body))
    return cues


def merge_cues(primary: list[Cue], secondary: list[Cue]) -> list[Cue]:
    """Keep primary timing; stack the text of any overlapping secondary cues beneath."""
    out: list[Cue] = []
    for p in primary:
        extra = [s.text for s in secondary if s.start < p.end and s.end > p.start]
        text = p.text + ("\n" + "\n".join(extra) if extra else "")
        out.append(Cue(p.start, p.end, text))
    return out


def format_srt(cues: list[Cue]) -> str:
    blocks = [f"{i}\n{_fmt_ts(c.start)} --> {_fmt_ts(c.end)}\n{c.text}\n"
              for i, c in enumerate(cues, 1)]
    return "\n".join(blocks) + "\n" if blocks else ""


def merge_files(primary_path, secondary_path, out_path) -> str:
    p = parse_srt(Path(primary_path).read_text(encoding="utf-8", errors="replace"))
    s = parse_srt(Path(secondary_path).read_text(encoding="utf-8", errors="replace"))
    if not p:
        raise ValueError(f"no subtitle cues parsed from {primary_path}")
    Path(out_path).write_text(format_srt(merge_cues(p, s)), encoding="utf-8")
    return str(out_path)
