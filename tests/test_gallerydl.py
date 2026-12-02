"""gallery-dl engine + recode/remux + orchestrator routing (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.gallerydl import GalleryDlEngine  # noqa: E402
from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402
from tarjim.security import UnsafeURL  # noqa: E402
from tarjim.store import Store  # noqa: E402

G = GalleryDlEngine()
Y = YtDlpEngine()
URL = "https://gallery.site/album/1"


def test_gallery_build_safe():
    argv, _red = G._build(URL, "/tmp/o", {})
    assert argv[0] == "gallery-dl"
    assert "-D" in argv and argv[argv.index("-D") + 1] == "/tmp/o"
    assert argv[-2] == "--" and argv[-1] == URL


def test_gallery_url_guarded():
    with pytest.raises(UnsafeURL):
        G._build("-evil--exec", "/tmp/o", {})


def test_gallery_redaction():
    argv, red = G._build(URL, "/tmp/o", {"cookies": "firefox", "proxy": "http://p:8080"})
    assert "firefox" in argv and "http://p:8080" in argv
    assert "firefox" not in red and red.count("***") == 2


def test_ytdlp_recode_remux():
    argv, _ = Y._build("https://x/v", "/tmp/o", {"recode_video": "mp4", "remux_video": "mkv"})
    assert argv[argv.index("--recode-video") + 1] == "mp4"
    assert argv[argv.index("--remux-video") + 1] == "mkv"


def test_orchestrator_selects_gallery():
    with Store(":memory:") as st:
        orch = Orchestrator(st)
        assert orch.select_engine("https://g/a", {"engine": "gallery-dl"}).name == "gallery-dl"
        assert orch.select_engine("https://g/a.mp4", {}).name == "http"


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
