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


def test_a_webm_download_becomes_one_mp4(tmp_path):
    video, burned = tmp_path / "clip.webm", tmp_path / "clip.burned.mp4"
    video.write_bytes(b"orig"); burned.write_bytes(b"burned")
    out = Orchestrator._keep_burned_only(_job([str(video)]), [str(video)], str(burned))
    assert out == str(tmp_path / "clip.mp4") and not video.exists() and not burned.exists()
