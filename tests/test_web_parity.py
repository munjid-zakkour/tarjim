"""Web UI parity with vidsub_web: advanced options, playlist/batch/course jobs,
server-rendered style card, font list."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import tarjim.api.server as server  # noqa: E402
from tarjim.api.server import _expand, _opts_from  # noqa: E402

H = {"X-Tarjim-Token": "t"}


def test_vidsub_options_are_validated_and_clamped():
    o = _opts_from({"preset": "whatsapp", "crf": "99", "max_size": "0", "clip": "0:30-1:00",
                    "sub_offset": "-1.5", "sponsorblock": "remove", "dual": "AR+en, ar+fr",
                    "whisper": True, "clean_subs": True, "hw": True,
                    "sub_shadow": "50", "sub_size_top": "18", "sub_outline_color": "#ff0000"})
    assert o["crf"] == 51 and o["max_size"] == 1 and o["clip"] == "0:30-1:00"
    assert o["max_height"] == 720 and o["burn"] is True          # from the preset
    assert o["sub_offset"] == -1.5 and o["sponsorblock_remove"] is True
    assert o["dual"] == "ar+en,ar+fr" and o["whisper"] is True and o["hwaccel"] == "auto"
    st = o["sub_style"]
    assert st["shadow"] == 10 and st["font_size_top"] == 18 and st["outline_colour"] == "&H000000FF"
    bad = _opts_from({"clip": "1;rm", "dual": "ar+en;x", "sponsorblock": "all", "preset": "nope",
                      "crf": "abc"})
    assert not {"clip", "dual", "crf"} & bad.keys() and not any(k.startswith("sponsorblock") for k in bad)


def test_batch_dedupes_skips_comments_and_caps():
    text = "# my list\nhttps://a.com/1\n\nhttps://a.com/1\nhttps://a.com/2\n"
    assert [u for u, _ in _expand("batch", {"text": text})] == ["https://a.com/1", "https://a.com/2"]
    many = "\n".join(f"https://a.com/{i}" for i in range(900))
    assert len(_expand("batch", {"text": many})) == 500


def test_course_takes_only_urls_never_paths_or_options():
    manifest = {"outdir": "/etc", "options": {"archive": "/tmp/x"}, "lectures": [
        {"video": "https://c.com/1", "subs": {"ar": "https://c.com/1.ar.srt", "en": "/etc/passwd",
                                             "../x": "https://c.com/x"},
         "options": {"sub_file": ["/etc/passwd"]}},
        "https://c.com/2"]}
    items = _expand("course", {"text": json.dumps(manifest)})
    assert items == [("https://c.com/1", {"sub_file": ["ar=https://c.com/1.ar.srt"], "burn": True}),
                     ("https://c.com/2", {})]


def test_course_keeps_lecture_names():
    manifest = {"lectures": [{"video": "https://c.com/1/video.mp4", "name": " الدرس 1 "},
                             {"video": "https://c.com/2/video.mp4", "name": 5}]}
    items = _expand("course", {"text": json.dumps(manifest)})
    assert [o.get("name") for _, o in items] == ["الدرس 1", None]   # a non-text name is ignored


def test_playlist_limit_reverse(monkeypatch):
    monkeypatch.setattr("tarjim.api.server.ytdlp_list_entries",
                        lambda url: [(str(i), f"https://y.com/{i}") for i in range(5)])
    got = _expand("playlist", {"url": "https://y.com/pl", "reverse": True, "limit": "2"})
    assert [u for u, _ in got] == ["https://y.com/4", "https://y.com/3"]


def _client(tmp_path, monkeypatch):
    app = server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db")
    return TestClient(app, base_url="http://127.0.0.1:8770")


def test_batch_job_queues_each_with_numbering(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(server.Orchestrator, "run",
                        lambda self, job, opts, **k: seen.append((job.url, opts)) or job)
    c = _client(tmp_path, monkeypatch)
    r = c.post("/api/jobs", headers=H, json={
        "kind": "batch", "text": "https://a.com/1\nnot a url\nhttps://a.com/2",
        "number": True, "start_number": 3, "crf": 20})
    d = r.json()
    assert r.status_code == 200 and d["queued"] == 2 and len(d["errors"]) == 1
    import time
    for _ in range(50):
        if len(seen) == 2:
            break
        time.sleep(0.05)
    by_url = dict(seen)
    assert by_url["https://a.com/1"]["name_prefix"] == "03 - " and by_url["https://a.com/2"]["crf"] == 20
    assert c.post("/api/jobs", headers=H, json={"kind": "batch", "text": ""}).status_code == 400
    assert c.post("/api/jobs", headers=H, json={"kind": "course", "text": "{bad"}).status_code == 400
    assert c.post("/api/jobs", headers=H, json={"kind": "weird", "text": "x"}).status_code == 400


def test_stylecard_and_fonts(tmp_path, monkeypatch):
    seen = {}

    def fake_card(png, style, ar_text=None, en_text=None, dual=False):
        seen.update(style=style, dual=dual, ar=ar_text)
        png.write_bytes(b"\x89PNG")
        return True
    monkeypatch.setattr("tarjim.core.burn.render_style_card", fake_card)
    c = _client(tmp_path, monkeypatch)
    d = c.post("/api/stylecard", headers=H, json={"sub_size": 40, "dual": True, "sample": "س" * 500}).json()
    assert d["png"].startswith("data:image/png;base64,") and seen["style"]["font_size"] == 40
    assert seen["dual"] is True and len(seen["ar"]) == 200
    assert c.post("/api/stylecard", json={}).status_code == 401
    assert "fonts" in c.get("/api/fonts", headers=H).json()
    page = c.get("/").text
    assert "[hidden]{display:none!important}" in page   # .multi{display:grid} must still hide
    assert all(f'id="{i}"' in page for i in ("kind", "multitext", "preset", "crf", "clip", "dual",
                                              "sponsor", "font", "cardbtn", "whisper"))
