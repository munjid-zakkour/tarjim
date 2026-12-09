"""Skip what was downloaded before by default (web and CLI); "Download again" opts out."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.api.server import _archive_default, _opts_from  # noqa: E402
from tarjim.core.orchestrator import SKIPPED, Orchestrator  # noqa: E402
from tarjim.engines import ytdlp  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.store import Store  # noqa: E402


def test_web_skips_by_default_unless_download_again():
    assert "archive" in _opts_from({"url": "u"})
    assert "archive" not in _opts_from({"url": "u", "redownload": True})
    assert "archive" in _opts_from({"url": "u", "redownload": True, "archive": True})


def test_config_off_means_download_again():
    with Store(":memory:") as st:
        d: dict = {}
        _archive_default(st, d)
        assert "redownload" not in d                      # unset -> skip
        st.set_setting("archive", "off")
        _archive_default(st, d)
        assert d["redownload"] is True


def test_engine_reports_an_archive_skip(monkeypatch, tmp_path):
    def fake_run(argv, cancel, on_line):
        on_line("[download] Me at the zoo has already been recorded in the archive")
        return 0, []
    monkeypatch.setattr(ytdlp, "run_lines", fake_run)
    monkeypatch.setattr(ytdlp.YtDlpEngine, "available", lambda self: True)
    res = ytdlp.YtDlpEngine().download("https://www.youtube.com/watch?v=jNQXAC9IVRw", str(tmp_path),
                                        {"archive": str(tmp_path / "a.txt")})
    assert res.ok and res.skipped and not res.files


def test_skipped_job_completes_with_a_note(tmp_path):
    class Eng:
        name = "fake"
        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, skipped=True)
    with Store(":memory:") as st:
        orch = Orchestrator(st, out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
        job = orch.run(orch.add("https://www.youtube.com/watch?v=jNQXAC9IVRw"), {"burn": True})
        assert job.state.value == "completed" and job.error == SKIPPED and not job.files
