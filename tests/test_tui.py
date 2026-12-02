"""TUI tests: the testable download worker + a headless app mount."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.security import UnsafeURL  # noqa: E402
from tarjim.store import Store  # noqa: E402
from tarjim.tui.worker import spawn_download  # noqa: E402


class FakeEng:
    name = "fake"

    def download(self, *a, **k):
        return EngineResult(ok=True, files=["/x/f.mp4"])


def _fac(st, out):
    return Orchestrator(st, out, ytdlp=FakeEng(), http=FakeEng())


def test_worker_completes(tmp_path):
    db = str(tmp_path / "t.db")
    job_id, _ev, thread = spawn_download(db, str(tmp_path), "https://v/a", orch_factory=_fac)
    thread.join(timeout=5)
    with Store(db) as st:
        assert st.get(job_id).state.value == "completed"


def test_worker_rejects_bad_url(tmp_path):
    with pytest.raises(UnsafeURL):
        spawn_download(str(tmp_path / "t.db"), str(tmp_path), "-evil")


def test_app_mounts_headless(tmp_path):
    pytest.importorskip("textual")
    import asyncio

    from tarjim.tui.app import TarjimTUI

    app = TarjimTUI(db_path=str(tmp_path / "t.db"), out_dir=str(tmp_path))

    async def go():
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.query_one("#jobs") is not None
            assert app.query_one("#go") is not None

    asyncio.run(go())
