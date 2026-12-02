"""Minimal, dependency-free i18n with CLDR plural categories.

One JSON catalog per locale in ``locales/``. A value is either a string
(``str.format(**params)``) or a dict of plural categories
(``zero/one/two/few/many/other``) selected by the locale's plural rule.
Shared by CLI, TUI and Web. English is the source/fallback.
"""
from __future__ import annotations

import json
from pathlib import Path

_LOCALES_DIR = Path(__file__).parent / "locales"
SUPPORTED = ["en", "zh-Hans", "es", "ar", "fr", "tr", "de"]
_DEFAULT = "en"


def _plural_category(locale: str, n: int) -> str:
    """CLDR plural category for ``n`` (integer rules; enough for counts)."""
    lang = locale.split("-")[0]
    if lang == "ar":  # Arabic: 6 forms
        m100 = n % 100
        if n == 0:
            return "zero"
        if n == 1:
            return "one"
        if n == 2:
            return "two"
        if 3 <= m100 <= 10:
            return "few"
        if 11 <= m100 <= 99:
            return "many"
        return "other"
    if lang in ("fr",):      # French: 0 and 1 are "one"
        return "one" if n in (0, 1) else "other"
    if lang in ("zh", "tr"):  # no plural distinction
        return "other"
    return "one" if n == 1 else "other"   # en, es, de


class Translator:
    def __init__(self, locale: str = _DEFAULT):
        self._cache: dict[str, dict] = {}
        self.set_locale(locale)

    def _load(self, locale: str) -> dict:
        if locale not in self._cache:
            f = _LOCALES_DIR / f"{locale}.json"
            try:
                self._cache[locale] = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._cache[locale] = {}
        return self._cache[locale]

    def set_locale(self, locale: str | None) -> None:
        self.locale = locale if locale in SUPPORTED else _DEFAULT

    def t(self, key: str, count: int | None = None, **params) -> str:
        entry = self._load(self.locale).get(key)
        if entry is None and self.locale != _DEFAULT:
            entry = self._load(_DEFAULT).get(key)
        if entry is None:
            return key  # visible missing-key marker
        if isinstance(entry, dict):
            cat = _plural_category(self.locale, count if count is not None else 0)
            entry = entry.get(cat) or entry.get("other") or next(iter(entry.values()))
        if count is not None:
            params.setdefault("count", count)
        try:
            return entry.format(**params)
        except (KeyError, IndexError):
            return entry


_global = Translator()


def t(key: str, count: int | None = None, **params) -> str:
    return _global.t(key, count=count, **params)


def set_locale(locale: str | None) -> None:
    _global.set_locale(locale)
