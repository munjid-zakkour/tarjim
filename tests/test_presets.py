"""Saved-preset store CRUD + merge semantics."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.store import Store  # noqa: E402


def test_preset_crud_roundtrip():
    with Store(":memory:") as st:
        opts = {"format_sel": "best", "audio_only": True, "sub_langs": "ar,en"}
        st.save_preset("hq", opts)
        assert st.get_preset("hq") == opts
        names = [n for n, _ in st.list_presets()]
        assert names == ["hq"]
        assert st.remove_preset("hq") is True
        assert st.get_preset("hq") is None
        assert st.remove_preset("nope") is False


def test_preset_upsert():
    with Store(":memory:") as st:
        st.save_preset("p", {"format_sel": "best"})
        st.save_preset("p", {"format_sel": "worst", "audio_only": True})
        assert st.get_preset("p") == {"format_sel": "worst", "audio_only": True}
        assert len(st.list_presets()) == 1


def test_preset_missing_is_none():
    with Store(":memory:") as st:
        assert st.get_preset("x") is None


def test_preset_merge_semantics():
    # The CLI applies: {**preset, **explicit} — explicit flags win.
    base = {"format_sel": "best", "audio_only": True}
    explicit = {"format_sel": "mp4"}
    assert {**base, **explicit} == {"format_sel": "mp4", "audio_only": True}


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1; print(f"  FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(_run())
