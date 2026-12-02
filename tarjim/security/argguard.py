"""Engine argument guard (audit finding H1 — argument/option injection).

yt-dlp and ffmpeg are invoked as argument *arrays* (never a shell string).
The remaining risk is a URL that begins with ``-`` being parsed as an option
(e.g. ``--exec``). We therefore:
  * reject any URL beginning with ``-``;
  * allow only an explicit scheme allowlist (http/https, optionally magnet);
  * always place ``--`` before positional URLs when building an arg list.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})


class UnsafeURL(ValueError):
    """Raised when a URL fails the safety checks."""


def guard_url(url: object, allow_magnet: bool = False) -> str:
    """Validate a single URL and return it, or raise :class:`UnsafeURL`."""
    if not isinstance(url, str):
        raise UnsafeURL("url must be a string")
    u = url.strip()
    if not u:
        raise UnsafeURL("empty url")
    if u[0] == "-":
        raise UnsafeURL("url may not start with '-' (argument injection)")
    if "\x00" in u or "\n" in u or "\r" in u:
        raise UnsafeURL("url contains control characters")

    sp = urlsplit(u)
    scheme = sp.scheme.lower()
    if allow_magnet and scheme == "magnet":
        return u  # magnet URIs have no netloc
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeURL(f"scheme {scheme!r} is not allowed")
    if not sp.netloc:
        raise UnsafeURL("url has no host")
    return u


def engine_args(
    flags: Sequence[str],
    urls: Iterable[object],
    allow_magnet: bool = False,
) -> list[str]:
    """Build a subprocess arg list: ``[*flags, '--', *safe_urls]``.

    Every URL is validated through :func:`guard_url`. The ``--`` terminator
    ensures nothing after it is parsed as an option, even defensively.
    """
    safe = [guard_url(u, allow_magnet=allow_magnet) for u in urls]
    return [*flags, "--", *safe]


_CLIP_RE = re.compile(r"^(?:\d+|\d{1,2}:\d{2}|\d+:\d{2}:\d{2})-(?:\d+|\d{1,2}:\d{2}|\d+:\d{2}:\d{2})$")


def validate_clip(spec: object) -> str:
    """Validate a trim range 'START-END' (seconds or h:mm:ss / m:ss). Returns it, or raises."""
    s = str(spec or "").strip()
    if not _CLIP_RE.match(s):
        raise UnsafeURL(f"invalid clip range {spec!r} (use START-END, e.g. 0:30-1:00)")
    return s
