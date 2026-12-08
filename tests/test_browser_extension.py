"""Browser extension: minimal permissions, loopback-only target, page only pre-fills,
`tarjim extension` installs it, `tarjim web` prefers the extension's port."""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tarjim import cli

EXT = Path(cli.__file__).parent / "assets" / "extension"


def test_manifest_is_minimal_and_complete():
    m = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))
    assert m["manifest_version"] == 3
    assert sorted(m["permissions"]) == ["activeTab", "contextMenus", "storage"]
    assert "host_permissions" not in m and "content_scripts" not in m   # reads no page content
    files = [m["action"]["default_popup"], m["background"]["service_worker"],
             *m["icons"].values(), *m["action"]["default_icon"].values(), *m["background"]["scripts"]]
    assert all((EXT / f).is_file() for f in files)
    for f in EXT.glob("*.html"):   # MV3: no inline or remote scripts
        html = f.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)", html) and "http" not in re.sub(
            r"<p class=\"note\">.*?</p>|placeholder=\"[^\"]*\"", "", html)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_lib_only_targets_loopback():
    script = """
import { normalizeAddress as n, targetFor as t, isSendable as s } from 'LIB';
const out = {
  ok: n('http://127.0.0.1:8765/'), lh: n('http://localhost:9000'), v6: n('http://[::1]:8765'),
  remote: n('http://evil.com:8765'), https: n('https://127.0.0.1:8765'), port: n('http://127.0.0.1:70000'),
  trick: n('http://127.0.0.1:8765@evil.com'), path: n('http://127.0.0.1:8765/x'),
  target: t('http://127.0.0.1:8765', 'https://youtu.be/a?b=1&c=2#t'),
  js: t('http://127.0.0.1:8765', 'javascript:alert(1)'), file: s('file:///etc/passwd'),
};
console.log(JSON.stringify(out));
""".replace("LIB", (EXT / "lib.js").as_uri())
    r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                       timeout=30)
    out = json.loads(r.stdout)
    assert out["ok"] == "http://127.0.0.1:8765" and out["lh"] and out["v6"]
    assert not any(out[k] for k in ("remote", "https", "port", "trick", "path", "js", "file"))
    assert out["target"] == "http://127.0.0.1:8765/#add=https%3A%2F%2Fyoutu.be%2Fa%3Fb%3D1%26c%3D2%23t"


def test_page_prefills_but_never_starts():
    from tarjim.api.page import APP_JS
    body = APP_JS[APP_JS.index("function fromExtension"):]
    body = body[:body.index("fromExtension();")]
    assert "$('url').value = u" in body and "history.replaceState" in body
    assert ".click()" not in body and "jpost" not in body and "innerHTML" not in body


def test_extension_command_copies_and_guards(tmp_path):
    r = CliRunner().invoke(cli.app, ["extension", "-o", str(tmp_path / "ext"), "--zip"])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "ext" / "manifest.json").is_file() and (tmp_path / "ext.zip").is_file()
    assert "chrome://extensions" in r.output
    other = tmp_path / "docs"
    other.mkdir()
    (other / "notes.txt").write_text("x")
    assert CliRunner().invoke(cli.app, ["extension", "-o", str(other)]).exit_code == 2


def test_web_prefers_extension_port(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()                                               # really in use by a server
    busy = s.getsockname()[1]
    monkeypatch.setattr(cli, "WEB_PORT", busy)
    try:
        assert cli._pick_port("127.0.0.1") != busy          # taken -> any free port
    finally:
        s.close()
    assert cli._pick_port("127.0.0.1") == busy              # free again -> the fixed one


def test_live_updates_end_when_server_stops(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import tarjim.api.server as server
    app = server.create_app(out_dir=str(tmp_path), token="t", db_path=tmp_path / "t.db")
    app.state.stopping = lambda: True               # what Ctrl+C sets via uvicorn's should_exit
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    r = c.get("/api/events?token=t")                # returns instead of streaming forever
    assert r.status_code == 200 and r.text == ""
