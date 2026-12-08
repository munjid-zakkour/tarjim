"""The Laravel/Filament integration's TarjimService, run for real with PHP (no Laravel):
argv per option, JSON parsing, failures, course manifests, and that the real tarjim
CLI accepts every flag it builds."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_RUN = Path(__file__).resolve().parent.parent / "integrations" / "laravel" / "tests" / "run.php"


@pytest.mark.skipif(os.name == "nt" or not shutil.which("php"), reason="needs PHP and a POSIX shebang")
def test_laravel_service_contract():
    env = dict(os.environ)
    real = Path(sys.executable).with_name("tarjim")
    if real.is_file() or shutil.which("tarjim"):
        env["TARJIM_REAL_BINARY"] = str(real) if real.is_file() else shutil.which("tarjim")
    r = subprocess.run(["php", str(_RUN)], capture_output=True, text=True, env=env, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all passed" in r.stdout
