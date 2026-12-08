"""HTTP engine filename/extension inference."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.engines.http import HttpEngine  # noqa: E402

D = HttpEngine._dest_name


def test_infers_extension_from_url():
    assert D("https://h/clip.mp4", {"name": "فيديو"}) == "فيديو.mp4"


def test_keeps_explicit_name_extension():
    assert D("https://h/clip.mp4", {"name": "my.mkv"}) == "my.mkv"


def test_name_from_url_when_unnamed():
    assert D("https://h/path/video.webm", {}) == "video.webm"


def test_bin_when_no_extension_anywhere():
    assert D("https://h/stream", {"name": "file"}) == "file.bin"


def test_dotted_name_is_not_an_extension():
    assert D("https://h/clip.mp4", {"name": "Lec 1.2"}) == "Lec 1.2.mp4"
    assert D("https://h/clip.mp4", {"name": "المحاضرة 3.1 - final"}) == "المحاضرة 3.1 - final.mp4"
    assert D("https://h/v1.0/stream", {}) == "stream.bin"          # nothing real: sniffed later
    assert D("https://h/clip.MP4", {"name": "x"}) == "x.MP4"


def test_query_string_stripped():
    assert D("https://h/clip.mp4?token=abc&x=1", {"name": "x"}) == "x.mp4"


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1; print(f"  FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(_run())
