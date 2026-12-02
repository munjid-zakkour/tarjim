"""i18n parity: every locale has the same keys as the source, and every
plural entry carries all the CLDR categories that locale can produce.
This is the missing-key / drift guard for translations.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tarjim.i18n as i18n  # noqa: E402
from tarjim.i18n import SUPPORTED, _plural_category  # noqa: E402

_LOC = Path(i18n.__file__).parent / "locales"


def _load(locale: str) -> dict:
    data = json.loads((_LOC / f"{locale}.json").read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if k != "_meta"}


def test_all_locales_have_source_keys():
    source = set(_load("en"))
    for loc in SUPPORTED:
        keys = set(_load(loc))
        assert keys == source, f"{loc}: missing {source - keys}, extra {keys - source}"


def test_plural_entries_cover_all_categories():
    en = _load("en")
    plural_keys = [k for k, v in en.items() if isinstance(v, dict)]
    assert plural_keys, "expected at least one plural key"
    for loc in SUPPORTED:
        cat = _load(loc)
        needed = {_plural_category(loc, n) for n in range(0, 200)}
        for key in plural_keys:
            value = cat[key]
            assert isinstance(value, dict), f"{loc}/{key} is not a plural dict"
            assert needed <= set(value), f"{loc}/{key} missing categories {needed - set(value)}"


def test_no_empty_values():
    for loc in SUPPORTED:
        for k, v in _load(loc).items():
            if isinstance(v, dict):
                assert all(str(x).strip() for x in v.values()), f"{loc}/{k} has an empty form"
            else:
                assert str(v).strip(), f"{loc}/{k} is empty"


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
