"""The CLI and the web page build burn options with the same shared helpers."""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from tarjim.api.server import _opts_from  # noqa: E402
from tarjim.cli import _build_opts  # noqa: E402
from tarjim.core.burn import make_style, pick_hwaccel  # noqa: E402
from tarjim.store import Store, archive_path  # noqa: E402


def test_make_style_clamps_and_ignores_bad_values():
    assert make_style() == {}
    s = make_style(font="Noto Naskh Arabic", size=500, size_top="30", colour="#FF0000",
                   outline_colour="black", outline="x", shadow=-3, margin=40)
    assert s == {"font": "Noto Naskh Arabic", "font_size": 200, "font_size_top": 30,
                 "primary_colour": "&H000000FF", "outline_colour": "&H00000000",
                 "shadow": 0.0, "margin_v": 40}           # outline "x" dropped


def test_pick_hwaccel():
    assert pick_hwaccel() is None
    assert pick_hwaccel(hw=True) == "auto"
    assert pick_hwaccel(crf=20) == "cpu"                  # a typed CRF means x264
    assert pick_hwaccel(hw=True, crf=20) == "auto"
    assert pick_hwaccel(crf=20, hwaccel="nvenc") == "nvenc"


@pytest.mark.parametrize("cli, web", [
    ({"sub_font": "Arial", "sub_size": 300, "sub_color": "yellow", "sub_outline": 2,
      "shadow": 1, "sub_margin": 30, "outline_colour": "#000000", "font_size_top": 20},
     {"sub_font": "Arial", "sub_size": 300, "sub_color": "yellow", "sub_outline": 2,
      "sub_shadow": 1, "sub_margin": 30, "sub_outline_color": "#000000", "sub_size_top": 20}),
    ({"hw": True, "crf": 22}, {"hw": True, "crf": 22}),
    ({"crf": 22}, {"crf": 22}),
    ({"archive": True}, {"archive": True}),
])
def test_cli_and_web_agree(cli, web):
    keys = ("sub_style", "hwaccel", "archive")
    with Store(":memory:") as st:
        a = _build_opts(cli, st)
    b = _opts_from(web)
    assert {k: a.get(k) for k in keys} == {k: b.get(k) for k in keys}
    assert any(a.get(k) for k in keys)


def test_archive_path_is_shared():
    with Store(":memory:") as st:
        assert _build_opts({"archive": True}, st)["archive"] == str(archive_path())
