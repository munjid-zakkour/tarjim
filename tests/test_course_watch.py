"""course manifest option-merging + watch clipboard helpers (no network)."""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typer.testing import CliRunner  # noqa: E402

from tarjim import cli  # noqa: E402

runner = CliRunner()


def test_course_opts_subs_map_to_subfile_and_imply_burn():
    opts = cli._course_opts({}, {"video": "u", "subs": {"ar": "u1", "en": "u2"}})
    assert opts["sub_file"] == ["ar=u1", "en=u2"]
    assert opts["burn"] is True                              # external subs imply burning


def test_course_opts_no_subs_no_burn_and_precedence():
    opts = cli._course_opts({"crf": 20, "burn": False}, {"options": {"crf": 18}})
    assert opts["crf"] == 18 and opts["burn"] is False       # lecture options win, no burn
    assert "sub_file" not in opts


def test_url_regex_extracts_first_url():
    assert cli._URL_RE.search("copy https://e.com/v?a=1 end").group(0) == "https://e.com/v?a=1"
    assert cli._URL_RE.search("no url here") is None


def test_clipboard_read_none_without_tool(monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda _c: None)
    assert cli._clipboard_read() is None


def test_course_command_dispatches_each_lecture(tmp_path, monkeypatch):
    seen = []

    class FakeJob:
        id = "j"

    class FakeStore:
        def get_setting(self, key, default=None):
            return default

        def get(self, _id):
            class J:
                def to_dict(self):
                    return {"state": "completed"}
            return J()

    class FakeOrch:
        def __init__(self, store, outdir):
            pass
        def add(self, url, **opts):
            seen.append((url, opts))
            return FakeJob()
        def run(self, job, opts):
            return job

    monkeypatch.setattr(cli, "_store", lambda: FakeStore())
    monkeypatch.setattr(cli, "Orchestrator", FakeOrch)

    manifest = tmp_path / "c.json"
    manifest.write_text(json.dumps({
        "options": {"crf": 20},
        "lectures": [
            {"video": "https://e.com/1", "subs": {"ar": "https://e.com/1.ar.vtt"}},
            "https://e.com/2",
        ],
    }), encoding="utf-8")
    res = runner.invoke(cli.app, ["course", str(manifest), "--json"])
    assert res.exit_code == 0
    assert [u for u, _ in seen] == ["https://e.com/1", "https://e.com/2"]
    assert seen[0][1]["sub_file"] == ["ar=https://e.com/1.ar.vtt"] and seen[0][1]["burn"]
    assert seen[1][1]["burn"] is False                        # plain URL, no subs -> no burn


def test_course_lecture_name_names_the_file():
    assert cli._course_opts({}, {"video": "u", "name": "المحاضرة 01"})["name"] == "المحاضرة 01"
    assert cli._course_opts({}, {"video": "u", "name": "x", "options": {"name": "y"}})["name"] == "y"
    assert cli._course_opts({"name": "shared"}, {"video": "u", "name": "L1"})["name"] == "L1"


def test_manifest_options_are_allowlisted():
    """A course file is untrusted: it can't set archive paths, hwaccel or other host-level options."""
    opts = cli._course_opts({}, {"video": "u", "options": {
        "archive": "/x", "hwaccel": "x -y /p", "cookies_from": "chrome", "crf": 20}})
    assert opts["crf"] == 20
    assert not {"archive", "hwaccel", "cookies_from"} & opts.keys()


@pytest.mark.parametrize("raw, want", [
    ("/abs", None), ("~/x", None), ("../x", None), ("a/../../x", None), ("", None), ("sub", "sub"),
])
def test_manifest_outdir_stays_under_cwd(raw, want):
    assert cli._manifest_outdir(raw) == want


def test_hwaccel_injection_never_reaches_ytdlp_args(tmp_path):
    from tarjim.engines.ytdlp import YtDlpEngine

    argv, _ = YtDlpEngine()._build("https://e.com/v", str(tmp_path),
                                   {"loudnorm": True, "hwaccel": "copy -f data -y /tmp/x"})
    args = " ".join(argv)
    assert "VideoConvertor:" in args
    assert "/tmp/x" not in args and "-f data" not in args
