"""Subtitle text handling: SRT parse/format, decoding (BOM/UTF-16/code pages), cleaning,
Arabic normalisation, Western digits, and merging two tracks into one bilingual .srt.

Stdlib-only SRT parse/format. shortcut: SRT in/out only (no WebVTT/ASS);
add a format sniffer if other inputs are ever needed.
"""
from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from pathlib import Path

from .lang import lang_tag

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
    p = parse_srt(read_sub(primary_path))
    s = parse_srt(read_sub(secondary_path))
    if not p:
        raise ValueError(f"no subtitle cues parsed from {primary_path}")
    Path(out_path).write_text(format_srt(merge_cues(p, s)), encoding="utf-8")
    return str(out_path)


# Sound annotations only: any [Music]; a (...) only when it is the whole line and
# at most 3 words — (Applause), (موسيقى هادئة) — or a caps cue leading it — (LAUGHS) Hi. Other brackets are content:
# (2020), (صلى الله عليه وسلم), (in dollars) stay.
_SOUND = re.compile(r"\[[^\[\]\n]{0,60}\]"
                    r"|^[ \t]*\([^()\s]{1,30}(?: [^()\s]{1,30}){0,2}\)[ \t]*$"   # <= 3 words
                    r"|^[ \t-]*\([A-Z][A-Z \-'!.,]{1,40}\)", re.M)
_HTML = re.compile(r"</?[a-zA-Z][^>]*>")
# Short religious formulas often sit alone on a line in brackets: content, never a sound cue.
_HONORIFIC = re.compile(r"\(\s*(?:ﷺ|صلى الله عليه وسلم|عليه السلام|عليها السلام|عليهم السلام"
                        r"|رضي الله عن(?:ه|ها|هم|هما)|رحم(?:ه|ها|هم) الله|عز وجل|جل جلاله"
                        r"|سبحانه وتعالى|سبحانه|تعالى)\s*\)")


def clean_cues(cues: list[Cue]) -> list[Cue]:
    """Drop sound cues and HTML tags, collapse whitespace, remove emptied cues."""
    out: list[Cue] = []
    for c in cues:
        t = _SOUND.sub(lambda m: m[0] if _HONORIFIC.search(m[0]) else "",
                       _HTML.sub("", c.text))     # per line, before lines are joined
        t = re.sub(r"[ \t]+", " ", t.replace("\n", " ")).strip(" -\u200f\u200e")
        if t:
            out.append(Cue(c.start, c.end, t))
    return out


def shift_cues(cues: list[Cue], offset_ms: int) -> list[Cue]:
    """Shift every cue; drop cues pushed entirely before zero."""
    out: list[Cue] = []
    for c in cues:
        if c.end + offset_ms > 0:
            out.append(Cue(c.start + offset_ms, c.end + offset_ms, c.text))
    return out


def clean_file(path) -> int:
    """Tidy an SRT in place. Returns the number of cues removed."""
    cues = parse_srt(read_sub(path))
    cleaned = clean_cues(cues)
    Path(path).write_text(format_srt(cleaned), encoding="utf-8")
    return len(cues) - len(cleaned)


def shift_file(path, offset_sec: float) -> bool:
    """Shift an SRT in place by offset seconds (may be negative)."""
    cues = parse_srt(read_sub(path))
    shifted = shift_cues(cues, int(round(offset_sec * 1000)))
    Path(path).write_text(format_srt(shifted), encoding="utf-8")
    return bool(shifted)



def clip_range(spec) -> tuple[float, float]:
    """'0:30-1:00' / '90-120' / '1:02:30-1:05:00' -> (start, end) in seconds."""
    from ..security import validate_clip

    def secs(t: str) -> float:
        n = 0.0
        for part in t.split(":"):
            n = n * 60 + int(part)
        return n
    a, b = validate_clip(spec).split("-")
    return secs(a), secs(b)


def clip_file(path, spec) -> bool:
    """Fit a full-length SRT to a clip of the video: keep the cues inside the range,
    shifted so the clip's start is 0. Returns True if any cue is left."""
    start, end = (int(x * 1000) for x in clip_range(spec))
    out = [Cue(max(c.start - start, 0), min(c.end, end) - start, c.text)
           for c in parse_srt(read_sub(path)) if c.end > start and c.start < end]
    Path(path).write_text(format_srt(out), encoding="utf-8")
    return bool(out)

# Arabic-Indic (٠-٩) and Persian (۰-۹) digits -> 0-9: Tarjim always writes Western digits.
_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_HARAKAT = re.compile("[ً-ْٰـ]")  # tashkeel + superscript-alef + tatweel


# The Windows code page old subtitle tools saved each language in (UTF-8 failed).
_CODEPAGE = {**dict.fromkeys(("ru", "uk", "bg", "sr", "mk", "be", "kk"), "cp1251"),
             **dict.fromkeys(("pl", "cs", "sk", "hu", "ro", "hr", "sl", "bs", "sq"), "cp1250"),
             **dict.fromkeys(("tr", "az"), "cp1254"), "el": "cp1253", "he": "cp1255",
             "yi": "cp1255", **dict.fromkeys(("lt", "lv", "et"), "cp1257"),
             "vi": "cp1258", "th": "cp874",
             **dict.fromkeys(("en", "fr", "de", "es", "it", "pt", "nl", "sv", "da", "no",
                              "nb", "fi", "id", "ms"), "cp1252")}


def decode_sub(data: bytes, lang: str | None = None) -> str:
    """Subtitle bytes -> text: UTF-8 (with or without BOM), UTF-16 with a BOM, else the
    Windows code page of ``lang`` (cp1251 for ru, …) — Windows-1256 when the language
    is Arabic/Persian/Urdu or unknown (it also keeps é/à/ç/ü where 1252 has them)."""
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        base = (lang or "").lower().replace("_", "-").split("-")[0]
        return data.decode(_CODEPAGE.get(base, "cp1256"), "replace")


def read_sub(path) -> str:
    return decode_sub(Path(path).read_bytes(), lang_tag(path))


def to_western_digits(text: str) -> str:
    """Arabic-Indic ٠-٩ / Persian ۰-۹ → 0-9."""
    return text.translate(_WESTERN)


def western_digits_file(path) -> bool:
    """Rewrite a subtitle file with Western digits, in place, as UTF-8 (a Windows-1256 or
    UTF-16 file is converted: ffmpeg and players expect UTF-8). True if digits changed."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError:
        return False
    text = decode_sub(raw, lang_tag(p))
    fixed = to_western_digits(text)
    if fixed.encode("utf-8") != raw:
        p.write_bytes(fixed.encode("utf-8"))   # bytes: text mode would turn \r\n into \r\r\n on Windows
    return fixed != text


_HAS_AR = re.compile("[\u0600-\u06FF]")
_AR_PUNCT = ((re.compile(r"(?<!\d),|,(?!\d)"), "\u060c"), (re.compile(";"), "\u061b"),
             (re.compile(r"\?"), "\u061f"))
_SPACE_BEFORE = re.compile("[ \t]+([\u060c\u061b\u061f.!:])")


def arabic_punctuation(line: str) -> str:
    """، ؛ ؟ on a line containing Arabic (not commas inside numbers), no space before them."""
    if not _HAS_AR.search(line):
        return line
    for rx, ar in _AR_PUNCT:
        line = rx.sub(ar, line)
    return re.sub(r"[ \t]{2,}", " ", _SPACE_BEFORE.sub(r"\1", line)).strip()


def normalize_arabic(text: str) -> str:
    """Display normalization: drop tashkeel/tatweel and, on lines that contain Arabic,
    use Arabic punctuation (، ؛ ؟) without a space before it.

    Conservative on meaning: hamza forms (أ إ آ — dropping them is search folding, and a
    spelling error on screen: آمن ≠ امن), ya (ي/ى) and ta-marbuta (ة) are left untouched;
    commas between digits (1,000) and non-Arabic lines are kept as they are.
    """
    out = []
    for line in _HARAKAT.sub("", text).split("\n"):
        out.append(arabic_punctuation(line))
    return "\n".join(out)


def transform_file(path, *, normalize: bool = False) -> bool:
    """Normalize Arabic text in an SRT, in place (digits always come out Western)."""
    cues = parse_srt(read_sub(path))
    if not cues:
        return False
    out: list[Cue] = []
    for c in cues:
        t = normalize_arabic(c.text) if normalize else c.text
        t = to_western_digits(t)
        out.append(Cue(c.start, c.end, t))
    Path(path).write_text(format_srt(out), encoding="utf-8")
    return True


def translate_file(src_path, out_path, from_lang: str, to_lang: str,
                   engine: str | None = None, cancel=None) -> bool:
    """Translate an SRT (timing kept) with the hybrid engine: Claude when
    ANTHROPIC_API_KEY is set, else offline Argos (see core.translate).
    Machine quality — review before publishing. False (nothing written) on failure."""
    from .translate import translate_texts
    cues = parse_srt(read_sub(src_path))
    if not cues:
        return False
    texts, used = translate_texts([c.text for c in cues], from_lang, to_lang, prefer=engine,
                                  cancel=cancel)
    if texts is None:
        return False
    Path(out_path).write_text(format_srt([Cue(c.start, c.end, t) for c, t in zip(cues, texts, strict=True)]),
                              encoding="utf-8")
    return True
