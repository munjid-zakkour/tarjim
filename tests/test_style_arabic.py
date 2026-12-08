"""Subtitle colour conversion + Arabic text normalization (pure, no ffmpeg)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core import subs  # noqa: E402
from tarjim.core.burn import ass_colour  # noqa: E402


def test_ass_colour_hex_name_and_passthrough():
    assert ass_colour("#FF0000") == "&H000000FF"      # RGB red -> ASS BGR
    assert ass_colour("white") == "&H00FFFFFF"
    assert ass_colour("00FF00") == "&H0000FF00"
    assert ass_colour("&H0012AB34") == "&H0012AB34"   # already ASS -> unchanged
    assert ass_colour("not-a-colour") == "&H00FFFFFF"  # falls back to default primary


def test_western_digits_and_normalize():
    assert subs.to_western_digits("٢٠٢٤ و۱۲") == "2024 و12"
    assert subs.normalize_arabic("أهلاً") == "أهلا"          # tashkeel dropped, hamza kept
    assert subs.normalize_arabic("آمنَ بإيمانٍ") == "آمن بإيمان"   # آمن ≠ امن: never folded
    assert subs.normalize_arabic("الــعــربية") == "العربية"  # tatweel removed


def test_transform_file_normalizes_and_westernizes_digits(tmp_path):
    p = tmp_path / "s.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:02,000\nأهلاً ٢٠٢٤\n", encoding="utf-8")
    assert subs.transform_file(p, normalize=True)
    t = p.read_text(encoding="utf-8")
    assert "أهلا 2024" in t and "٢" not in t


def test_downloaded_and_generated_subs_get_western_digits(tmp_path):
    from tarjim.core.orchestrator import Orchestrator
    from tarjim.engines.base import EngineResult
    from tarjim.store import Store

    video = tmp_path / "v [id].mp4"
    video.write_bytes(b"\0")
    sidecar = tmp_path / "v [id].ar.srt"
    sidecar.write_text("1\n00:00:01,000 --> 00:00:02,000\nعام ٢٠٢٤ و۳\n", encoding="utf-8")

    class Eng:
        name = "fake"

        def download(self, url, out_dir, opts, on_progress=None, cancel=None):
            return EngineResult(ok=True, files=[str(video)])

    orch = Orchestrator(Store(":memory:"), out_dir=str(tmp_path), ytdlp=Eng(), http=Eng())
    orch.run(orch.add("https://x.com/v"), {})
    assert "عام 2024 و3" in sidecar.read_text(encoding="utf-8")


def test_cli_has_no_arabic_digits_option():
    from typer.testing import CliRunner

    from tarjim import cli
    assert "--ar-digits" not in CliRunner().invoke(cli.app, ["get", "--help"]).output
