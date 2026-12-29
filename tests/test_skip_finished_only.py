"""Only a finished, identical request whose file is still there is skipped."""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core import burn  # noqa: E402
from tarjim.core.orchestrator import SKIPPED, Orchestrator, options_key  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.store import Store  # noqa: E402


class Eng:
    """yt-dlp as Tarjim sees it: skips archived ids, records at once, reuses files."""
    name = "fake"

    def __init__(self):
        self.fetched = 0

    def download(self, url, out_dir, opts, on_progress=None, cancel=None):
        arc = Path(opts["archive"])
        if "site ID1" in arc.read_text().splitlines():
            return EngineResult(ok=True, skipped=True, skipped_id="ID1")
        f = Path(out_dir) / ("v.mp3" if opts.get("audio_only") else "v.mp4")
        reused = f.exists()
        if not reused:
            self.fetched += 1
            f.write_bytes(b"video")
        with arc.open("a") as a:
            a.write("site ID1\n")
        return EngineResult(ok=True, files=[str(f)], reused=[str(f)] if reused else [])


@pytest.fixture
def ask(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr("tarjim.core.orchestrator.is_burned",
                        lambda f: Path(f).is_file() and Path(f).read_bytes() == b"burned")
    monkeypatch.setattr(burn, "burn_subtitles",
                        lambda v, s, o, **kw: not (kw["cancel"] and kw["cancel"].is_set())
                        and bool(Path(o).write_bytes(b"burned")))
    with Store(":memory:") as st:
        eng = Eng()
        orch = Orchestrator(st, str(out), ytdlp=eng, http=eng)

        def run(cancel=None, **opts):
            return orch.run(orch.add("https://e.com/v"), {"archive": str(tmp_path / "archive.txt"), **opts},
                            cancel=cancel,
                            on_progress=lambda e: cancel and "Burning" in e.speed and cancel.set())
        run.eng, run.out, run.root = eng, out, tmp_path
        yield run


def test_the_same_request_is_skipped_and_lists_its_files(ask):
    assert not ask().error
    again = ask()
    assert again.error == SKIPPED and again.files == [str(ask.out / "v.mp4")] and ask.eng.fetched == 1
    assert not (ask.root / "archive.txt").exists()


def test_other_options_are_not_skipped(ask):
    ask()
    assert ask(audio_only=True).files == [str(ask.out / "v.mp3")]
    assert not ask(max_height=720).error and ask.eng.fetched == 3    # not the 1080p file handed back
    assert not ask().error                                           # v.mp4 is the 720p one now


def test_a_deleted_file_is_downloaded_again(ask):
    ask()
    (ask.out / "v.mp4").unlink()
    assert not ask().error and ask.eng.fetched == 2


def test_a_canceled_burn_is_burned_on_retry_without_a_new_download(ask):
    (ask.out / "v.ar.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nنص\n", encoding="utf-8")
    assert ask(cancel=threading.Event(), burn=True).state.value == "canceled"
    done = ask(burn=True)
    assert not done.error and (ask.out / "v.mp4").read_bytes() == b"burned" and ask.eng.fetched == 1
    skipped = ask(burn=True)
    assert skipped.error == SKIPPED and skipped.opts["burned_only"]     # the editor won't re-burn it
    assert str(ask.out / "v.ar.srt") in skipped.files


def test_download_again_replaces_the_record(ask):
    ask()
    assert not ask(archive=None, overwrite=True, max_height=720).error and ask.eng.fetched == 2
    assert ask(max_height=720).error == SKIPPED       # the new file is known ...
    assert not ask().error and ask.eng.fetched == 3   # ... and the one it replaced is not


def test_a_failed_burn_is_not_recorded(ask):
    assert "no subtitles" in ask(burn=True).error
    assert ask(burn=True).error != SKIPPED


def test_an_old_archive_is_still_honoured(ask):
    (ask.root / "archive.txt").write_text("site ID1\n")
    assert ask().error == SKIPPED and ask.eng.fetched == 0


def test_key_ignores_how_the_video_is_fetched():
    assert options_key({"burn": True, "aria2c": True, "name_prefix": "01 - ", "_x": 1}) == options_key({"burn": True})
    assert options_key({"auto_subs": False}) != options_key({})
