"""The frozen Windows app registers its DLL folders (sentencepiece's vcomp140 lives in *.libs)."""
import os
import runpy
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "packaging" / "rthook_dlls.py"


def test_hook_registers_bundle_and_libs_folders(tmp_path, monkeypatch):
    for d in ("sentencepiece.libs", "numpy.libs", "sentencepiece"):
        (tmp_path / d).mkdir()
    added = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(os, "add_dll_directory", lambda d: added.append(d) or d, raising=False)
    ns = runpy.run_path(str(HOOK))
    assert sorted(added) == sorted(str(tmp_path / d) for d in ("", "numpy.libs", "sentencepiece.libs"))
    assert len(ns["_tarjim_dll_dirs"]) == 3     # handles kept alive


def test_hook_does_nothing_when_not_frozen(monkeypatch):
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    called = []
    monkeypatch.setattr(os, "add_dll_directory", lambda d: called.append(d), raising=False)
    runpy.run_path(str(HOOK))
    assert called == []
