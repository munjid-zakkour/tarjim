"""Web UI: favicon served, and the options panel maps to engine opts."""
from __future__ import annotations

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402


def _client(tmp_path, monkeypatch, seen):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    db = tmp_path / "t.db"   # created lazily on first Store open
    monkeypatch.setattr(server.Orchestrator, "run",
                        lambda self, job, opts, **kw: seen.update(opts=opts))
    monkeypatch.setattr(server.threading, "Thread",
                        lambda target, daemon: types.SimpleNamespace(start=target))
    return TestClient(server.create_app(out_dir=str(tmp_path), token="t", db_path=db),
                      base_url="http://127.0.0.1:8770")


def test_favicon_served(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, {})
    r = c.get("/favicon.svg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in r.text
    assert '<link rel="icon"' in c.get("/?token=t").text


def test_options_map_to_opts(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    h = {"X-Tarjim-Token": "t"}
    c.post("/api/jobs", json={"url": "https://x.com/v", "dual_burn": True,
                              "embed_subs": True, "thumbnail": True,
                              "max_height": 1080, "audio": True}, headers=h)
    o = seen["opts"]
    assert o["dual_burn"] == "ar+en" and o["burn"] is True   # dual implies burn
    assert o["embed_subs"] is True and o["subtitles"] is True
    assert o["thumbnail"] is True and o["max_height"] == 1080 and o["audio_only"] is True


def test_plain_burn_without_dual(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    c.post("/api/jobs", json={"url": "https://x.com/v", "burn": True},
           headers={"X-Tarjim-Token": "t"})
    assert seen["opts"]["burn"] is True and "dual_burn" not in seen["opts"]


def test_style_and_arabic_opts(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    c.post("/api/jobs", json={"url": "https://x.com/v", "sub_color": "#FF0000",
                              "sub_size": 32, "sub_margin": 40, "sub_outline": 2.0,
                              "ar_normalize": True, "ar_digits": True},  # ar_digits: removed, ignored
           headers={"X-Tarjim-Token": "t"})
    o = seen["opts"]
    assert o["ar_normalize"] is True and "ar_digits" not in o
    s = o["sub_style"]
    assert s["primary_colour"] == "&H000000FF" and s["font_size"] == 32
    assert s["margin_v"] == 40 and s["outline"] == 2.0


def test_page_has_style_editor_and_preview(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, {})
    html = c.get("/?token=t").text
    assert 'id="color"' in html and 'id="pv"' in html and 'id="arnorm"' in html
    assert "updatePreview" in c.get("/app.js").text


def test_burn_language_selector(tmp_path, monkeypatch):
    seen: dict = {}
    c = _client(tmp_path, monkeypatch, seen)
    h = {"X-Tarjim-Token": "t"}
    # "one language" path: burn a single chosen language
    c.post("/api/jobs", json={"url": "https://x.com/v", "burn": True, "burn_lang": "en"}, headers=h)
    assert seen["opts"]["burn"] is True and seen["opts"]["burn_lang"] == "en"
    # the page offers none / ar / en / both
    html = c.get("/?token=t").text
    assert 'id="burnsel"' in html
    assert 'value="ar+en"' in html and 'value="en"' in html and 'value=""' in html


def test_theme_comes_from_cookies(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch, {})
    assert 'data-mode="system" data-theme="system"' in c.get("/?token=t").text
    c.cookies.set("tarjim_theme", "dark")
    assert 'data-theme="dark"' in c.get("/?token=t").text
    c.cookies.set("tarjim_theme", "custom")
    c.cookies.set("tarjim_colors", "101820-e3c66b")
    page = c.get("/?token=t").text
    assert 'data-theme="dark" style="--bg:#101820;--accent:#e3c66b"' in page   # dark background -> dark base
    assert 'value="custom" checked' in page and 'id="tbg" type="color" value="#101820"' in page
    c.cookies.set("tarjim_colors", '"><script>x</script>')                    # junk -> defaults
    c.cookies.set("tarjim_theme", "<b>")
    page = c.get("/?token=t").text
    assert "<script>x" not in page and 'data-theme="system"' in page


def test_page_language_from_cookie(tmp_path, monkeypatch):
    import json
    import re

    from tarjim.api.page import LANGUAGES
    from tarjim.i18n import Translator
    c = _client(tmp_path, monkeypatch, {})
    assert '<html lang="ar" dir="rtl"' in c.get("/?token=t").text   # default
    web_keys = [k for k in Translator("en")._load("en") if k.startswith("web.")]
    for code, _ in LANGUAGES:
        assert all(k in Translator(code)._load(code) for k in web_keys), code   # no silent fallback
        c.cookies.set("tarjim_lang", code)
        page = c.get("/?token=t").text
        assert f'<html lang="{code}" dir="{"rtl" if code == "ar" else "ltr"}"' in page
        strings = json.loads(re.search(r'id="i18n">(.*?)</script>', page, re.S)[1])
        assert strings["web.empty"] == Translator(code).t("web.empty")
        if code != "ar":   # only the brand, the Arabic preview sample and "العربية" in the menu stay
            body = page.split("<body>")[1].replace("ترجِم", "").replace("نموذج ترجمة عربية", "").replace("العربية", "")
            assert not re.search("[؀-ۿ]", body.split('id="i18n"')[0]), code
    c.cookies.set("tarjim_lang", "xx")
    assert '<html lang="ar"' in c.get("/?token=t").text
