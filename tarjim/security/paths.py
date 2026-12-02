"""Download-root confinement (audit findings M2 / delete-scope safety).

Writes and deletes must stay inside the configured download roots. We resolve
real paths (following symlinks) and verify containment before any such op —
so a crafted name, a symlink, or ``..`` can never escape the roots.
"""
from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path


class OutsideRoot(ValueError):
    """Raised when a path resolves outside every configured root."""


def _resolved_roots(roots: Iterable[os.PathLike | str]) -> list[Path]:
    out = []
    for r in roots:
        out.append(Path(r).expanduser().resolve())
    if not out:
        raise OutsideRoot("no download roots configured")
    return out


def resolve_within_root(path: os.PathLike | str, roots: Iterable[os.PathLike | str]) -> Path:
    """Resolve ``path`` and return it iff it is inside one of ``roots``.

    Raises :class:`OutsideRoot` otherwise. Use this before every write/delete.
    """
    rp = Path(path).expanduser().resolve()
    for root in _resolved_roots(roots):
        try:
            rp.relative_to(root)
            return rp
        except ValueError:
            continue
    raise OutsideRoot(f"{rp} is outside the configured download roots")


def is_within_root(path: os.PathLike | str, roots: Iterable[os.PathLike | str]) -> bool:
    """Boolean form of :func:`resolve_within_root` (never raises)."""
    try:
        resolve_within_root(path, roots)
        return True
    except OutsideRoot:
        return False
