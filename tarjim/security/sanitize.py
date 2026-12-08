"""Filename sanitization (audit finding M2).

Guarantees about the returned string:
  * NFC-normalized Unicode (Arabic letters and spaces preserved);
  * no path separators, control chars, or Windows-illegal chars;
  * no Unicode bidirectional override/isolate characters (e.g. U+202E);
  * never a Windows reserved device name (CON, NUL, COM1, ...);
  * no leading/trailing dots or spaces; never "." / ".." / empty;
  * length capped (extension preserved when possible).
"""
from __future__ import annotations

import re
import unicodedata

# Characters illegal on Windows/most filesystems, plus C0/C1 control + DEL.
_ILLEGAL = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f\x80-\x9f]')

# Unicode bidi overrides/embeddings/isolates — stripped to defuse U+202E tricks.
_BIDI = {cp: None for cp in (
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,   # LRE RLE PDF LRO RLO
    0x2066, 0x2067, 0x2068, 0x2069,            # LRI RLI FSI PDI
    0x200E, 0x200F,                            # LRM RLM
    0x061C,                                    # Arabic letter mark
    0xFEFF,                                    # zero-width no-break space / BOM
)}

_RESERVED = {"CON", "PRN", "AUX", "NUL"} \
    | {f"COM{i}" for i in range(1, 10)} \
    | {f"LPT{i}" for i in range(1, 10)}

MAX_LEN = 200


def sanitize_filename(name: object, fallback: str = "video", max_len: int = MAX_LEN) -> str:
    """Return a safe single-path-component filename derived from ``name``."""
    if not isinstance(name, str):
        name = str(name)

    name = unicodedata.normalize("NFC", name)   # 1) normalize
    name = name.translate(_BIDI)                 # 2) strip bidi overrides
    name = _ILLEGAL.sub("_", name)               # 3) remove separators/illegal/control
    name = name.replace("..", "_")               # 4) defuse traversal tokens
    name = re.sub(r"\s+", " ", name).strip()     # 5) collapse whitespace
    name = name.lstrip(" .-").rstrip(" .")       # 6) no leading dot/space/'-' (option-like), no trailing dot/space

    if not name or name in {".", ".."}:
        return fallback

    # 7) Windows reserved device names (with or without extension).
    stem = name.split(".", 1)[0].upper()
    if stem in _RESERVED:
        name = "_" + name

    # 8) length cap, preserving a short extension when present.
    if len(name) > max_len:
        if "." in name:
            base, ext = name.rsplit(".", 1)
            if 0 < len(ext) <= 10:
                name = base[: max(1, max_len - len(ext) - 1)].rstrip(" .") + "." + ext
            else:
                name = name[:max_len].rstrip(" .")
        else:
            name = name[:max_len].rstrip(" .")

    return name or fallback
