"""Web API security tests (audit M1): token, Origin/Host, CSP."""
from __future__ import annotations

import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from tarjim.api.server import create_app  # noqa: E402

TOKEN = "test-token-123"
BASE = "http://127.0.0.1:8770"


def _client():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    app = create_app(out_dir=tempfile.gettempdir(), token=TOKEN, db_path=tmp.name, port=8770)
    return TestClient(app, base_url=BASE)


def test_api_requires_token():
    c = _client()
    assert c.get("/api/jobs").status_code == 401
    assert c.get("/api/jobs", headers={"X-Tarjim-Token": "wrong"}).status_code == 401
    assert c.get("/api/jobs", headers={"X-Tarjim-Token": TOKEN}).status_code == 200


def test_cross_origin_rejected():
    c = _client()
    r = c.get("/api/jobs", headers={"X-Tarjim-Token": TOKEN, "Origin": "http://evil.example"})
    assert r.status_code == 403


def test_non_local_host_rejected():
    c = _client()
    r = c.get("/api/jobs", headers={"X-Tarjim-Token": TOKEN, "Host": "evil.example"})
    assert r.status_code == 403


def test_page_gives_the_token_only_to_who_has_it():
    """Any program or account on this computer can ask for the page."""
    c = _client()
    for path in ("/", "/?token=wrong", "/?token="):
        r = c.get(path)
        assert r.status_code == 401 and TOKEN not in r.text and "set-cookie" not in r.headers
        assert "script-src 'self'" in r.headers["content-security-policy"]
    assert TOKEN in c.get(f"/?token={TOKEN}").text
    assert TOKEN in c.get("/").text                       # the link left a cookie (reload, extension)
    assert c.get("/api/jobs").status_code == 401          # which is no key to the API
    other = TestClient(create_app(out_dir=tempfile.gettempdir(), token="new", port=8771,
                                  db_path=tempfile.mkdtemp() + "/t.db"), base_url="http://127.0.0.1:8771")
    other.cookies = c.cookies
    assert other.get("/").status_code == 401              # nor to a server on another port


def test_index_has_csp_and_token():
    c = _client()
    r = c.get(f"/?token={TOKEN}")
    assert r.status_code == 200
    assert "script-src 'self'" in r.headers.get("content-security-policy", "")
    assert "tarjim-token" in r.text and TOKEN in r.text
    assert r.headers.get("x-frame-options") == "DENY"



def test_lan_mode_needs_the_password():
    """--allow-lan --password: a LAN Host works, but the page (which carries the token)
    needs a sign-in; the API still needs the token; other origins stay out."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    app = create_app(out_dir=tempfile.gettempdir(), token=TOKEN, db_path=tmp.name,
                     password="s3cret")
    c = TestClient(app, base_url="http://192.168.1.20:8765")
    r = c.get("/")
    assert r.status_code == 401 and TOKEN not in r.text and "form-action 'self'" in \
        r.headers["content-security-policy"]
    r = c.post("/login", data={"password": "wrong"}, follow_redirects=False)
    assert r.status_code == 401 and "tarjim_auth" not in r.headers.get("set-cookie", "")
    r = c.post("/login", data={"password": "s3cret"}, follow_redirects=False)
    assert r.status_code == 303 and "HttpOnly" in r.headers["set-cookie"]
    r = c.get("/")                                     # the cookie signs the page in
    assert r.status_code == 200 and TOKEN in r.text
    assert c.get("/api/jobs").status_code == 401       # the API still wants the token
    assert c.get("/api/jobs", headers={"X-Tarjim-Token": TOKEN}).status_code == 200
    r = c.get("/api/jobs", headers={"X-Tarjim-Token": TOKEN, "Origin": "http://evil.example"})
    assert r.status_code == 403


def test_parallel_wrong_passwords_wait_their_turn(monkeypatch):
    """Guesses sent at once still cost one delay each: the check is serialized."""
    import asyncio
    import threading

    import tarjim.api.server as server

    live = {"now": 0, "max": 0}
    real_sleep = asyncio.sleep

    async def tracked(_s):
        live["now"] += 1
        live["max"] = max(live["max"], live["now"])
        await real_sleep(0.05)
        live["now"] -= 1

    monkeypatch.setattr(server.asyncio, "sleep", tracked)
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    app = create_app(out_dir=tempfile.gettempdir(), token=TOKEN, db_path=tmp.name,
                     password="s3cret")
    with TestClient(app, base_url="http://192.168.1.20:8765") as c:
        codes = []
        ts = [threading.Thread(target=lambda: codes.append(
            c.post("/login", data={"password": "x"}).status_code)) for _ in range(4)]
        for th in ts:
            th.start()
        for th in ts:
            th.join()
    assert codes == [401] * 4 and live["max"] == 1


def test_loopback_with_password_needs_sign_in():
    """Shared computers: `tarjim web --allow-lan` without --host stays on 127.0.0.1 but
    the page and the API need the password first (the threat model recommends this)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    app = create_app(out_dir=tempfile.gettempdir(), token=TOKEN, db_path=tmp.name,
                     password="s3cret")
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    r = c.get("/")
    assert r.status_code == 401 and TOKEN not in r.text
    assert c.get("/api/jobs").status_code == 401


def test_local_mode_has_no_login():
    assert _client().post("/login", data={"password": "x"}).status_code == 404

def test_create_job_rejects_unsafe_url():
    c = _client()
    r = c.post("/api/jobs", headers={"X-Tarjim-Token": TOKEN}, json={"url": "-evil--exec"})
    assert r.status_code == 400


def test_app_js_served_no_inline_needed():
    c = _client()
    r = c.get("/app.js")
    assert r.status_code == 200 and "X-Tarjim-Token" in r.text


def test_events_send_everything_once_then_only_changes(tmp_path):
    import json as _json

    from tarjim.api.server import _events_frame
    from tarjim.core.job import Job
    from tarjim.store import Store
    db = str(tmp_path / "e.db")
    a, b = Job(url="https://x/a", opts={"proxy": "x"}), Job(url="https://x/b")
    with Store(db) as st:
        st.save(a)
        st.save(b)

    def data(frame):
        assert frame.startswith("data: ") and frame.endswith("\n\n")
        return _json.loads(frame[len("data: "):])

    frame, state = _events_frame(db)
    first = data(frame)
    assert {j["url"] for j in first["jobs"]} == {"https://x/a", "https://x/b"}
    assert "opts" not in first["jobs"][0]                      # not shown, not sent
    assert _events_frame(db, prev=state)[0] is None            # nothing changed: no frame
    with Store(db) as st:
        a.progress = 42.0
        st.save(a)
        st.delete(b.id)
    frame, state = _events_frame(db, prev=state)
    d = data(frame)
    assert [j["progress"] for j in d["changed"]] == [42.0] and d["removed"] == [b.id]
    assert "jobs" not in d


def test_lan_password_comes_from_env_not_argv(monkeypatch):
    """--allow-lan takes the password from TARJIM_WEB_PASSWORD (argv shows in `ps`)."""
    from typer.testing import CliRunner

    import tarjim.api.server as server
    import tarjim.cli as cli
    seen = {}
    monkeypatch.setattr(server, "create_app", lambda **kw: seen.update(kw) or (_ for _ in ()).throw(
        SystemExit(0)))
    monkeypatch.setattr(cli, "_store", lambda: types.SimpleNamespace(set_setting=lambda *a: None))
    r = CliRunner().invoke(cli.app, ["web", "--host", "127.0.0.1", "--port", "8799", "--allow-lan",
                                     "--no-open"], env={"TARJIM_WEB_PASSWORD": "from-env"})
    assert seen.get("password") == "from-env", r.output
    r = CliRunner().invoke(cli.app, ["web", "--allow-lan", "--no-open", "--port", "8799"],
                           env={"TARJIM_WEB_PASSWORD": ""})
    assert r.exit_code == 2 and "TARJIM_WEB_PASSWORD" in r.output   # no tty: no prompt


def test_web_leaves_the_token_for_the_launcher_while_it_runs(tmp_path, monkeypatch):
    import stat
    import time

    from typer.testing import CliRunner

    import tarjim.cli as cli
    f = tmp_path / "web.token"
    monkeypatch.setattr(cli, "web_token_file", lambda port: f)
    monkeypatch.setattr(cli, "_store", lambda: types.SimpleNamespace(set_setting=lambda *a: None))
    monkeypatch.setattr(cli, "default_db_path", lambda: tmp_path / "t.db", raising=False)
    monkeypatch.setattr("tarjim.api.server.create_app", lambda **kw: seen.update(kw) or fastapi.FastAPI())
    seen, taken = {}, []

    def run(self):
        if taken:                                  # the port is another server's
            raise SystemExit(1)
        self.started = True
        for _ in range(200):
            if f.exists() and f.read_text():
                break
            time.sleep(0.02)
        seen.update(text=f.read_text(), mode=stat.S_IMODE(f.stat().st_mode))

    monkeypatch.setattr("uvicorn.Server.run", run)
    args = ["web", "--no-open", "--port", "8799"]
    r = CliRunner().invoke(cli.app, args)
    assert seen["text"] == seen["token"] and not f.exists(), r.output
    assert os.name == "nt" or seen["mode"] == 0o600
    f.write_text("theirs")
    taken.append(1)
    CliRunner().invoke(cli.app, args)
    assert f.read_text() == "theirs"
