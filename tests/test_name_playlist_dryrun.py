"""Custom output name (-n), playlist expansion, and --dry-run (no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typer.testing import CliRunner  # noqa: E402

import tarjim.core.batch as batch_mod  # noqa: E402
import tarjim.core.subscriptions as subs_mod  # noqa: E402
from tarjim import cli  # noqa: E402
from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402
from tarjim.security import sanitize_filename  # noqa: E402

runner = CliRunner()


def _out_template(opts: dict) -> str:
    argv, _ = YtDlpEngine()._build("https://e.com/v", "/out", opts)
    return argv[argv.index("-o") + 1]


def test_name_overrides_output_template():
    o = _out_template({"name": "My Clip!"})
    assert o.endswith(".%(ext)s") and "%(title)s" not in o
    assert sanitize_filename("My Clip!") in o


def test_default_template_without_name():
    assert _out_template({}).endswith("%(title)s [%(id)s].%(ext)s")


def test_get_dry_run_prints_command_without_downloading(monkeypatch):
    class _ReadOnly:  # dry-run only reads defaults; it never writes the store
        def get_setting(self, key, default=None):
            return default

    monkeypatch.setattr(cli, "_store", _ReadOnly)
    res = runner.invoke(cli.app, ["get", "https://e.com/v", "-n", "clip", "--dry-run"])
    assert res.exit_code == 0
    assert "yt-dlp" in res.stdout and "https://e.com/v" in res.stdout
    assert "clip.%(ext)s" in res.stdout


def test_playlist_reverse_then_limit_and_burn(monkeypatch):
    entries = [("1", "https://e.com/a"), ("2", "https://e.com/b"), ("3", "https://e.com/c")]
    monkeypatch.setattr(subs_mod, "ytdlp_list_entries", lambda _u: entries)
    captured: dict = {}

    def fake_dl(_db, _out, urls, opts=None, max_workers=3, number_start=None):
        captured["urls"], captured["opts"] = list(urls), opts
        return [{"state": "completed"} for _ in urls]

    monkeypatch.setattr(batch_mod, "download_many", fake_dl)
    res = runner.invoke(cli.app, ["playlist", "https://e.com/pl",
                                  "--limit", "2", "--reverse", "--burn", "--json"])
    assert res.exit_code == 0
    assert captured["urls"] == ["https://e.com/c", "https://e.com/b"]  # reversed, then first 2
    assert captured["opts"] == {"burn": True}
