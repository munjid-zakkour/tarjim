"""`tarjim list` filtering: --search (URL/file substring) and --state."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typer.testing import CliRunner  # noqa: E402

import tarjim.cli as cli  # noqa: E402
from tarjim.core.job import Job, JobState  # noqa: E402
from tarjim.store import Store  # noqa: E402

runner = CliRunner()


def _seed(db: str):
    with Store(db) as st:
        st.save(Job(url="https://youtube.com/watch?v=aaa", files=["/x/arabic.mp4"]))
        j2 = Job(url="https://vimeo.com/123")
        j2.state = JobState.COMPLETED
        st.save(j2)


def _ids(result):
    return json.loads(result.stdout)


def test_list_filters(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    _seed(db)
    monkeypatch.setattr(cli, "_store", lambda: Store(db))

    assert len(_ids(runner.invoke(cli.app, ["list", "--json"]))) == 2         # all

    r = runner.invoke(cli.app, ["list", "--search", "vimeo", "--json"])        # URL match
    assert r.exit_code == 0 and len(_ids(r)) == 1 and "vimeo" in _ids(r)[0]["url"]

    assert len(_ids(runner.invoke(cli.app, ["list", "-s", "arabic", "--json"]))) == 1  # file match
    assert len(_ids(runner.invoke(cli.app, ["list", "-s", "zzz", "--json"]))) == 0     # no match

    r = runner.invoke(cli.app, ["list", "--state", "completed", "--json"])     # state filter
    assert len(_ids(r)) == 1 and _ids(r)[0]["state"] == "completed"


def test_list_unknown_state_errors(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    _seed(db)
    monkeypatch.setattr(cli, "_store", lambda: Store(db))
    r = runner.invoke(cli.app, ["list", "--state", "bogus"])
    assert r.exit_code == 2


def test_history_counts_burned_videos_under_either_name(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    with Store(db) as st:
        for files, opts in ((["/x/a.mp4"], {"burned_only": True}),      # only the burned copy kept
                            (["/x/b.mp4", "/x/b.burned.mp4"], {}), (["/x/c.mp4"], {})):
            st.save(Job(url="https://e.com/v", state=JobState.COMPLETED, files=files, opts=opts))
    monkeypatch.setattr(cli, "_store", lambda: Store(db))
    res = json.loads(runner.invoke(cli.app, ["history", "--stats", "--json"]).stdout)
    assert (res["downloads"], res["burned"]) == (3, 2)
