"""After a successful burn only the burned video remains (under the download's name)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.job import Job  # noqa: E402
from tarjim.core.orchestrator import Orchestrator  # noqa: E402


def _job(files):
    j = Job(url="https://e.com/v")
    j.files = list(files)
    return j


def test_burned_copy_replaces_the_download(tmp_path):
    video, srt, burned = tmp_path / "clip.mp4", tmp_path / "clip.ar.srt", tmp_path / "clip.burned.mp4"
    video.write_bytes(b"orig"); srt.write_text("1"); burned.write_bytes(b"burned")
    job = _job([str(video), str(srt)])
    out = Orchestrator._keep_burned_only(job, [str(video)], str(burned))
    assert out == str(video) and video.read_bytes() == b"burned" and not burned.exists()
    assert srt.exists() and job.files == [str(srt)] and job.opts["burned_only"]


def test_study_keeps_the_original_with_its_track(tmp_path, monkeypatch):
    from tarjim.core import burn
    from tarjim.core.presets import BUILTIN
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store
    video = tmp_path / "v.mp4"
    video.write_bytes(b"orig")
    (tmp_path / "v.ar.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nنص\n", encoding="utf-8")
    muxed = []
    monkeypatch.setattr(burn, "mux_subs", lambda v, tracks: muxed.append(tracks) or True)
    monkeypatch.setattr(burn, "burn_subtitles", lambda v, s, o, **kw: bool(o.write_bytes(b"burned")))

    class Eng:
        name = "fake"

        def download(self, *a, **k):
            return EngineResult(ok=True, files=[str(video)])

    for preset, videos in (("study", ["v.burned.mp4", "v.mp4"]), ("coursera", ["v.mp4"])):
        with Store(":memory:") as st:
            orch = Orchestrator(st, str(tmp_path), ytdlp=Eng(), http=Eng())
            job = orch.run(orch.add("https://e.com/v"), dict(BUILTIN[preset]))
        assert sorted(p.name for p in tmp_path.glob("*.mp4")) == videos and muxed.pop()
        assert bool(job.opts.get("burned_only")) == (preset == "coursera")
        (tmp_path / "v.burned.mp4").unlink(missing_ok=True)


def test_a_webm_download_becomes_one_mp4(tmp_path):
    video, burned = tmp_path / "clip.webm", tmp_path / "clip.burned.mp4"
    video.write_bytes(b"orig"); burned.write_bytes(b"burned")
    out = Orchestrator._keep_burned_only(_job([str(video)]), [str(video)], str(burned))
    assert out == str(tmp_path / "clip.mp4") and not video.exists() and not burned.exists()
