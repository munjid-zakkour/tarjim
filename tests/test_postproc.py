"""yt-dlp post-processing arg-building: live, hardware encoding, loudnorm."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402

Y = YtDlpEngine()
URL = "https://x.com/v"


def _argv(opts):
    return Y._build(URL, "/tmp/out", opts)[0]


def _ppa(argv):
    return argv[argv.index("--postprocessor-args") + 1]


def test_live_from_start():
    assert "--live-from-start" in _argv({"live": True})


def test_hwaccel_videotoolbox():
    a = _argv({"hwaccel": "videotoolbox"})          # --hw alone: the burn's encoder only,
    assert "--recode-video" not in a and "--postprocessor-args" not in a   # no recode
    a = _argv({"hwaccel": "videotoolbox", "recode_video": "mp4"})
    assert a[a.index("--recode-video") + 1] == "mp4"
    assert _ppa(a) == "VideoConvertor:-c:v h264_videotoolbox"


def test_loudnorm_only():
    a = _argv({"loudnorm": True})
    assert _ppa(a) == "VideoConvertor:-af loudnorm"


def test_hwaccel_plus_loudnorm():
    a = _argv({"hwaccel": "nvenc", "loudnorm": True})
    assert _ppa(a) == "VideoConvertor:-c:v h264_nvenc -af loudnorm"


def test_hwaccel_respects_explicit_recode():
    a = _argv({"hwaccel": "qsv", "recode_video": "mkv"})
    assert a[a.index("--recode-video") + 1] == "mkv"       # not overridden to mp4
    assert _ppa(a) == "VideoConvertor:-c:v h264_qsv"


def test_no_postproc_by_default():
    assert "--postprocessor-args" not in _argv({})


def test_aria2c_external_downloader():
    a = _argv({"aria2c": True})
    assert a[a.index("--downloader") + 1] == "aria2c"
    assert a[a.index("--downloader-args") + 1] == "aria2c:-x16 -s16 -k1M"
    assert "--downloader" not in _argv({})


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
