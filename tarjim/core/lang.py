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
