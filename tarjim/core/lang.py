"""Language codes: one rule for the CLI, the web page and the pipeline.

Codes are ISO 639-1/-3 (2-3 letters), accepted in any case and used lowercase.
Stdlib only and imports nothing else from tarjim, so any module can use it.
"""
from __future__ import annotations

import re
from pathlib import Path

LANG_CODE = re.compile(r"[a-z]{2,3}")


def is_lang(code) -> bool:
    return bool(LANG_CODE.fullmatch(str(code or "").strip().lower()))


def split_langs(spec) -> list[str]:
    """'AR, en' / ['ar', 'en'] -> ['ar', 'en'] (lowercased, order kept, no validation)."""
    items = spec if isinstance(spec, (list, tuple, set)) else str(spec or "").split(",")
    return list(dict.fromkeys(s for s in (str(x).strip().lower() for x in items) if s))


def lang_tag(path) -> str | None:
    """The language part of a sidecar name: 'movie.pt-BR.srt' -> 'pt-BR' (None if absent)."""
    parts = Path(path).name.split(".")
    return parts[-2] if len(parts) >= 3 else None


def sub_lang_of(path) -> str:
    """Base language of a subtitle file: 'name [id].ar-en.srt' -> 'ar'; 'und' if none."""
    base = re.split(r"[-_]", (lang_tag(path) or "").lower(), maxsplit=1)[0]
    return base if is_lang(base) else "und"


# Common short words per Latin-script language (enough to tell subtitles apart).
_STOPWORDS = {
    "en": "the and you to is it that of what this in i not we have",
    "fr": "le la les et vous est pas je que une des un ce qui dans",
    "es": "el la los que de y es no en un una por lo se las",
    "de": "der die das und ist nicht ich sie es zu ein den mit wir",
    "it": "il che di non è la un per una sono ma lo gli mi ho",
    "pt": "o que não de é um uma para com os você se em do da",
    "tr": "bir ve bu da de ne için ben sen mi çok var değil o ama",
    "nl": "de het een en is niet ik je dat van wat op te zijn",
}
_STOPSETS = {k: set(v.split()) for k, v in _STOPWORDS.items()}


def guess_lang(text: str) -> str:
    """Best-effort language of subtitle text ('und' when unsure): the script first
    (Arabic, Cyrillic, CJK…), then common words for Latin-script languages."""
    counts = {"ar": 0, "ru": 0, "he": 0, "el": 0, "th": 0, "ko": 0, "ja": 0, "zh": 0,
              "latin": 0}
    for ch in text:
        o = ord(ch)
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFEFF:
            counts["ar"] += 1
        elif 0x0400 <= o <= 0x04FF:
            counts["ru"] += 1
        elif 0x0590 <= o <= 0x05FF:
            counts["he"] += 1
        elif 0x0370 <= o <= 0x03FF:
            counts["el"] += 1
        elif 0x0E00 <= o <= 0x0E7F:
            counts["th"] += 1
        elif 0xAC00 <= o <= 0xD7AF:
            counts["ko"] += 1
        elif 0x3040 <= o <= 0x30FF:
            counts["ja"] += 1
        elif 0x4E00 <= o <= 0x9FFF:
            counts["zh"] += 1
        elif ch.isascii() and ch.isalpha() or 0x00C0 <= o <= 0x024F:
            counts["latin"] += 1
    if counts["ja"] and counts["zh"]:      # Japanese mixes kanji with kana
        counts["ja"] += counts.pop("zh")
    script = max(counts, key=counts.get)
    if not counts[script]:
        return "und"
    if script == "ar":   # Persian writes ی/ک (and adds پ چ ژ گ) where Arabic has ي/ك/ة
        fa = sum(text.count(c) for c in "یکپچژگ")
        return "fa" if fa > sum(text.count(c) for c in "يكة") else "ar"
    if script != "latin":
        return script
    words = re.findall(r"[^\W\d_]+", text.lower())
    scores = {lang: sum(w in s for w in words) for lang, s in _STOPSETS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "und"
