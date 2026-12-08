"""yt-dlp engine argument-building tests (no network): P1 options + safety."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402
from tarjim.security import UnsafeURL, validate_clip  # noqa: E402

ENG = YtDlpEngine()
URL = "https://x.com/v"


def _argv(opts):
    argv, _redacted = ENG._build(URL, "/tmp/out", opts)
    return argv


def test_basic_has_separator_and_url_last():
    argv = _argv({})
    assert argv[0] == "yt-dlp" and "--no-playlist" in argv
    assert argv[-2] == "--" and argv[-1] == URL
    assert argv.index("--") < argv.index(URL)


def test_url_still_guarded():
    with pytest.raises(UnsafeURL):
        ENG._build("-evil--exec", "/tmp/out", {})


def test_subtitles_embed_vs_write():
    a = _argv({"subtitles": True, "sub_langs": "ar,en"})
    assert "--sub-langs" in a and a[a.index("--sub-langs") + 1] == "ar,en"
    assert "--write-subs" in a and "--embed-subs" not in a
    b = _argv({"embed_subs": True, "sub_langs": "ar"})
    assert "--embed-subs" in b and "--write-subs" not in b


def test_sponsorblock_remove_wins():
    a = _argv({"sponsorblock_remove": True, "sponsorblock_mark": "sponsor"})
    assert a[a.index("--sponsorblock-remove") + 1] == "all"
    assert "--sponsorblock-mark" not in a
    b = _argv({"sponsorblock_mark": "sponsor,selfpromo"})
    assert b[b.index("--sponsorblock-mark") + 1] == "sponsor,selfpromo"


def test_clip_valid_and_invalid():
    a = _argv({"clip": "0:30-1:00"})
    assert a[a.index("--download-sections") + 1] == "*0:30-1:00"
    with pytest.raises(UnsafeURL):
        ENG._build(URL, "/tmp/out", {"clip": "evil; rm -rf /"})


def test_chapters_metadata_thumbnail():
    a = _argv({"embed_chapters": True, "split_chapters": True, "metadata": True, "thumbnail": True})
    for flag in ("--embed-chapters", "--split-chapters", "--embed-metadata", "--embed-thumbnail"):
        assert flag in a


def test_performance_flags():
    a = _argv({"concurrent_fragments": 8, "limit_rate": "2M"})
    assert a[a.index("--concurrent-fragments") + 1] == "8"   # explicit value wins
    assert a[a.index("--limit-rate") + 1] == "2M"


def test_concurrent_fragments_default():
    a = _argv({})
    assert a[a.index("--concurrent-fragments") + 1] == "4"   # sane default when unset
    b = _argv({"aria2c": True})
    assert "--concurrent-fragments" not in b                 # external downloader owns concurrency


def test_secret_redaction():
    argv, redacted = ENG._build(URL, "/tmp/out", {"cookies": "firefox", "proxy": "http://p:8080"})
    assert "firefox" in argv and "http://p:8080" in argv            # real command runs with them
    assert "firefox" not in redacted and "http://p:8080" not in redacted  # kept log is scrubbed
    assert redacted.count("***") == 2


def test_validate_clip_forms():
    for ok in ("0:30-1:00", "90-120", "1:02:30-1:05:00", "5-10"):
        assert validate_clip(ok) == ok
    for bad in ("", "abc", "0:30", "1:00-", "-5-10", "0:30 - 1:00"):
        with pytest.raises(UnsafeURL):
            validate_clip(bad)


def test_po_token():
    a = _argv({"po_token": "web.gvs+ABC"})
    assert a[a.index("--extractor-args") + 1] == "youtube:po_token=web.gvs+ABC"


def test_extractor_args_passthrough():
    a = _argv({"extractor_args": "youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416"})
    assert a[a.index("--extractor-args") + 1] == "youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416"
    assert "--extractor-args" not in _argv({})



def test_tokens_are_redacted_from_kept_command():
    _argv_, red = ENG._build(URL, "/tmp/out", {"po_token": "SECRET1", "extractor_args": "x:k=SECRET2"})
    assert "SECRET1" in " ".join(_argv_) and "SECRET2" in " ".join(_argv_)
    assert "SECRET" not in red


def test_output_path_lines():
    from tarjim.engines.ytdlp import _ALREADY, _DEST, _MERGE

    for line, path in [
        ("[download] Destination: /o/a.mp4", "/o/a.mp4"),
        ("[ExtractAudio] Destination: /o/a.mp3", "/o/a.mp3"),
        ("[VideoConvertor] Converting video from webm to mp4; Destination: /o/a.mp4", "/o/a.mp4"),
    ]:
        assert _DEST.search(line).group(1) == path
    assert _MERGE.search('[Merger] Merging formats into "/o/a.mkv"').group(1) == "/o/a.mkv"
    assert _ALREADY.search("[download] /o/a.mp4 has already been downloaded").group(1) == "/o/a.mp4"
    assert not _DEST.search("title text [download] Destination: /etc/passwd")   # not at line start


def test_files_outside_out_dir_are_ignored(tmp_path, monkeypatch):
    import io

    import tarjim.engines.ytdlp as y

    out = tmp_path / "out"
    out.mkdir()
    (out / "v.mp4").write_bytes(b"x")
    other = tmp_path / "secret.txt"
    other.write_text("x")

    class P:
        pid = 0
        stdout = io.StringIO(f"[download] Destination: {out / 'v.mp4'}\n"
                             f"[download] Destination: {other}\n")
        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(y.YtDlpEngine, "available", lambda self: True)
    import tarjim.engines.base as base
    monkeypatch.setattr(base.subprocess, "Popen", lambda *a, **k: P())
    res = y.YtDlpEngine().download(URL, str(out), {})
    assert res.ok and res.files == [str(out / "v.mp4")]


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


def test_auto_subs_default_on_unless_all_languages():
    """vidsub fetched auto captions by default; never with 'all' (~100 YouTube translations)."""
    assert "--write-auto-subs" in _argv({"burn": True})                      # ar.*,en.*
    assert "--write-auto-subs" in _argv({"subtitles": True, "sub_langs": "ar"})
    assert "--write-auto-subs" not in _argv({"subtitles": True})             # all
    assert "--write-auto-subs" not in _argv({"burn": True, "auto_subs": False})
    assert "--write-auto-subs" in _argv({"subtitles": True, "auto_subs": True})


def test_subtitle_fetch_failure_is_not_fatal():
    """yt-dlp aborts the video on a failed subtitle fetch unless -i (ignoreerrors=True)."""
    assert "--ignore-errors" in _argv({"burn": True})
    assert "--ignore-errors" not in _argv({})
