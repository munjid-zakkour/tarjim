"""Web API security tests (audit M1): token, Origin/Host, CSP."""
from __future__ import annotations

import os
import sys
import tempfile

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


def test_index_has_csp_and_token():
    c = _client()
    r = c.get("/")
    assert r.status_code == 200
    assert "script-src 'self'" in r.headers.get("content-security-policy", "")
    assert "tarjim-token" in r.text and TOKEN in r.text
    assert r.headers.get("x-frame-options") == "DENY"


def test_create_job_rejects_unsafe_url():
    c = _client()
    r = c.post("/api/jobs", headers={"X-Tarjim-Token": TOKEN}, json={"url": "-evil--exec"})
    assert r.status_code == 400


def test_app_js_served_no_inline_needed():
    c = _client()
    r = c.get("/app.js")
    assert r.status_code == 200 and "X-Tarjim-Token" in r.text


def test_events_payload_is_sse_frame(tmp_path):
    from tarjim.api.server import _events_payload
    from tarjim.core.job import Job
    from tarjim.store import Store
    db = str(tmp_path / "e.db")
    with Store(db) as st:
        st.save(Job(url="https://x/v"))
    frame = _events_payload(db)
    assert frame.startswith("data: ") and frame.endswith("\n\n")
    import json as _json
    data = _json.loads(frame[len("data: "):].strip())
    assert len(data["jobs"]) == 1 and data["jobs"][0]["url"] == "https://x/v"
