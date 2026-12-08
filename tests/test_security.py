"""Security-core tests: adversarial cases + randomized fuzzing.

Runnable two ways:
    python3 -m pytest tests/test_security.py
    python3 tests/test_security.py          # standalone (no pytest needed)
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.security import (  # noqa: E402
    OutsideRoot,
    UnsafeURL,
    engine_args,
    guard_url,
    is_within_root,
    resolve_within_root,
    sanitize_filename,
)
from tarjim.security.sanitize import _BIDI, _RESERVED, MAX_LEN  # noqa: E402

_SEPARATORS = set('/\\')
_BIDI_CHARS = {chr(cp) for cp in _BIDI}


def _assert_safe(result: str, max_len: int = MAX_LEN) -> None:
    assert isinstance(result, str) and result, f"empty result: {result!r}"
    assert result not in {".", ".."}, result
    assert not (_SEPARATORS & set(result)), f"separator in {result!r}"
    assert not any(ord(c) < 0x20 or ord(c) == 0x7f for c in result), f"control in {result!r}"
    assert not (_BIDI_CHARS & set(result)), f"bidi override in {result!r}"
    assert result == result.strip(" ."), f"leading/trailing dot/space in {result!r}"
    assert result.split(".", 1)[0].upper() not in _RESERVED, f"reserved: {result!r}"
    assert unicodedata.normalize("NFC", result) == result, f"not NFC: {result!r}"
    assert len(result) <= max_len, f"too long: {len(result)}"


# ---------------------------------------------------------------- sanitize

def test_sanitize_adversarial():
    cases = {
        "../../etc/passwd": None,
        "a/b\\c": None,
        'name:with*illegal?"<>|chars': None,
        "CON": None, "nul.txt": None, "COM1": None, "LPT9.mp4": None,
        "  trailing spaces   ": None,
        "trailing dots....": None,
        ".hidden": None,
        "‮exe.txt": None,            # RLO bidi trick
        "video‏‎": None,
        "": None, ".": None, "..": None, "...": None,
        "\x00\x01\x1f": None,
        "فيديو عربي.mp4": "فيديو عربي.mp4",   # Arabic preserved
        "normal name.mkv": "normal name.mkv",
        "x" * 500 + ".mp4": None,
    }
    for raw in cases:
        _assert_safe(sanitize_filename(raw))
    # Arabic & normal names pass through essentially unchanged
    assert sanitize_filename("فيديو عربي.mp4") == "فيديو عربي.mp4"
    assert sanitize_filename("normal name.mkv") == "normal name.mkv"
    assert sanitize_filename("--output.mp4") == "output.mp4"     # never looks like an option
    # RLO char is stripped
    assert "‮" not in sanitize_filename("‮exe.txt")
    # reserved names get prefixed, not kept
    assert sanitize_filename("CON") != "CON"
    # long name keeps its extension
    out = sanitize_filename("x" * 500 + ".mp4")
    assert out.endswith(".mp4") and len(out) <= MAX_LEN


def test_sanitize_fuzz():
    alphabet = list("abcABCفيд123 .") + list('/\\:*?"<>|') + \
        ["\x00", "\x01", "\x1f", "\x7f", "‮", "‏", "﻿", "é", "ö", "ß"] + \
        list("CONULPTM0123456789")
    rng = random.Random(1337)
    for _ in range(8000):
        n = rng.randint(0, 48)
        raw = "".join(rng.choice(alphabet) for _ in range(n))
        _assert_safe(sanitize_filename(raw))


# ---------------------------------------------------------------- argguard

def test_guard_url_accepts_valid():
    for u in ["https://example.com/v", "http://a.b/c?d=1", "https://例え.jp/動画"]:
        assert guard_url(u) == u


def test_guard_url_rejects():
    bad = ["-x", "--exec=rm -rf /", "", "   ", "ftp://x/y", "file:///etc/passwd",
           "javascript:alert(1)", "https://", "data:text/html,x", "http:/nohost"]
    for u in bad:
        try:
            guard_url(u)
            assert False, f"should have rejected {u!r}"
        except UnsafeURL:
            pass


def test_guard_url_magnet_opt_in():
    m = "magnet:?xt=urn:btih:abc"
    try:
        guard_url(m)
        assert False, "magnet must be rejected unless opted in"
    except UnsafeURL:
        pass
    assert guard_url(m, allow_magnet=True) == m


def test_engine_args_inserts_separator():
    args = engine_args(["yt-dlp", "-f", "best"], ["https://x.com/a"])
    assert "--" in args and args.index("--") < args.index("https://x.com/a")
    assert args == ["yt-dlp", "-f", "best", "--", "https://x.com/a"]
    try:
        engine_args(["yt-dlp"], ["-malicious"])
        assert False, "must reject option-like url"
    except UnsafeURL:
        pass


def test_guard_url_fuzz():
    alphabet = list("-htps:/.abc0 ") + ["\n", "\x00"]
    rng = random.Random(7)
    for _ in range(4000):
        raw = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 20)))
        try:
            got = guard_url(raw)
        except UnsafeURL:
            continue
        assert not got.startswith("-")
        assert got.split(":", 1)[0].lower() in {"http", "https"}


# ---------------------------------------------------------------- paths

def test_paths_confinement():
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
        rootp = Path(root)
        assert is_within_root(rootp / "sub" / "a.mp4", [root])
        assert resolve_within_root(rootp / "x.mp4", [root]) == (rootp / "x.mp4").resolve()
        assert not is_within_root("/etc/passwd", [root])
        assert not is_within_root(rootp / ".." / "escape.mp4", [root])
        assert not is_within_root(Path(outside) / "f.mp4", [root])
        # symlink escape: a link inside root pointing outside must be rejected
        link = rootp / "link"
        try:
            os.symlink(outside, link)
            assert not is_within_root(link / "f.mp4", [root])
        except (OSError, NotImplementedError):
            pass  # symlinks unavailable on this platform
        # no roots configured -> rejected
        try:
            resolve_within_root(rootp / "a", [])
            assert False
        except OutsideRoot:
            pass


def _run_standalone() -> int:
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_run_standalone())
