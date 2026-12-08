"""Argos must work in the frozen desktop app, which ships without stanza/torch."""
import importlib.util
import sys

from tarjim.core import translate as tr


def test_argos_runs_without_torch(monkeypatch):
    """Argos must not need stanza/torch: MiniSBD is the default and stanza gets a stub."""
    # set-then-delete so monkeypatch restores both afterwards, even if they were absent
    monkeypatch.setenv("ARGOS_CHUNK_TYPE", "")
    monkeypatch.delenv("ARGOS_CHUNK_TYPE")
    monkeypatch.setitem(sys.modules, "stanza", None)
    monkeypatch.delitem(sys.modules, "stanza")
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda n, *a: None if n == "stanza" else real(n, *a))
    for m in ("argostranslate", "argostranslate.package", "argostranslate.translate"):
        monkeypatch.setitem(sys.modules, m, None)    # stop before anything real is imported
    assert tr._argos_translator("en", "ar") is None
    assert tr._argos_translator("en", "ar") is None   # again: the stub must not break the check
    assert tr.os.environ["ARGOS_CHUNK_TYPE"] == "MINISBD"
    assert sys.modules["stanza"].__spec__ is None    # the stub, not the real package
