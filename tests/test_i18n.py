"""i18n tests: catalog loading, fallback, Arabic 6-form plurals."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.i18n import SUPPORTED, Translator  # noqa: E402


def test_basic_lookup_and_locale():
    en = Translator("en")
    assert en.t("action.download") == "Download"
    ar = Translator("ar")
    assert ar.t("action.download") == "تنزيل"
    assert ar.t("app.title") == "ترجِم"


def test_missing_key_returns_key():
    assert Translator("en").t("no.such.key") == "no.such.key"


def test_fallback_to_english():
    # a key only guaranteed in the source catalog still resolves for any locale
    assert Translator("tr").t("action.download") == "İndir"
    # unknown locale falls back to en
    assert Translator("xx").t("action.download") == "Download"


def test_english_plural():
    en = Translator("en")
    assert en.t("msg.jobs", count=1) == "1 download"
    assert en.t("msg.jobs", count=5) == "5 downloads"


def test_arabic_six_plural_forms():
    ar = Translator("ar")
    assert ar.t("msg.jobs", count=0) == "لا تنزيلات"       # zero
    assert ar.t("msg.jobs", count=1) == "تنزيل واحد"        # one
    assert ar.t("msg.jobs", count=2) == "تنزيلان"           # two
    assert ar.t("msg.jobs", count=3) == "3 تنزيلات"         # few (3..10)
    assert ar.t("msg.jobs", count=11) == "11 تنزيلًا"       # many (11..99)
    assert ar.t("msg.jobs", count=100) == "100 تنزيل"       # other


def test_all_locales_load():
    for loc in SUPPORTED:
        assert Translator(loc).t("app.title"), f"{loc} missing app.title"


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
