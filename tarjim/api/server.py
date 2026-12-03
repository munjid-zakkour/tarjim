"""FastAPI app for the local Web UI.

Security (audit M1):
  * bound to 127.0.0.1 by default (see the `web` CLI command);
  * every /api/* call needs the per-session token (constant-time compare);
  * Host and Origin must be loopback — DNS-rebinding / cross-site defense;
  * strict Content-Security-Policy (no inline scripts) + hardening headers.
"""
from __future__ import annotations

import asyncio
import json
import secrets
import threading
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse

from ..core.burn import ass_colour
from ..core.orchestrator import _TRUE, Orchestrator
from ..store import Store, default_db_path
from .page import APP_JS, FAVICON_SVG, render_index


def _style_from(data: dict) -> dict:
    """Burn style dict from the page's style controls (bad values ignored)."""
    style: dict = {}
    if data.get("sub_color"):
        style["primary_colour"] = ass_colour(data["sub_color"])
    if data.get("sub_font"):
        style["font"] = str(data["sub_font"])
    for src, dst, cast in (("sub_size", "font_size", int), ("sub_margin", "margin_v", int),
                           ("sub_outline", "outline", float)):
        if data.get(src) not in (None, ""):
            try:
                style[dst] = cast(data[src])
            except (TypeError, ValueError):
                pass
    return style

_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'")
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _is_local(hostvalue: str) -> bool:
    if not hostvalue:
        return False
    hn = hostvalue.rsplit(":", 1)[0].strip("[]") if ":" in hostvalue else hostvalue
    return hn in _LOOPBACK


def _events_payload(db_path) -> str:
    """One Server-Sent-Events frame: the current job list."""
    with Store(db_path) as st:
        jobs = [j.to_dict() for j in st.list()]
    return "data: " + json.dumps({"jobs": jobs}, ensure_ascii=False) + "\n\n"


def create_app(out_dir: str = ".", token: str | None = None,
               db_path=None, port: int = 8770) -> FastAPI:
    token = token or secrets.token_urlsafe(24)
    db_path = db_path if db_path is not None else default_db_path()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    cancels: dict[str, threading.Event] = {}

    def check_host_origin(request: Request) -> None:
        if not _is_local(request.headers.get("host", "")):
            raise HTTPException(403, "non-local Host rejected")
        origin = request.headers.get("origin")
        if origin and not _is_local(urlsplit(origin).netloc):
            raise HTTPException(403, "cross-origin rejected")

    def require_auth(request: Request) -> None:
        check_host_origin(request)
        tok = request.headers.get("x-tarjim-token") or request.query_params.get("token")
        if not tok or not secrets.compare_digest(tok, token):
            raise HTTPException(401, "unauthorized")

    @app.middleware("http")
    async def _headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = _CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        return resp

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        check_host_origin(request)
        with Store(db_path) as st:
            ensure_ar = (st.get_setting("ensure_arabic") or "") in _TRUE
        return HTMLResponse(render_index(token, ensure_arabic=ensure_ar))

    @app.get("/app.js")
    def appjs(request: Request):
        check_host_origin(request)
        return PlainTextResponse(APP_JS, media_type="application/javascript")

    @app.get("/favicon.svg")
    def favicon():  # tab icon; no auth (static asset, no data leak)
        return Response(FAVICON_SVG, media_type="image/svg+xml",
                        headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/jobs")
    def list_jobs(request: Request):
        require_auth(request)
        with Store(db_path) as st:
            return {"jobs": [j.to_dict() for j in st.list()]}

    @app.get("/api/events")
    def events(request: Request):
        require_auth(request)  # EventSource sends the token via ?token=

        async def gen():
            while not await request.is_disconnected():
                yield _events_payload(db_path)
                await asyncio.sleep(1.0)
        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.post("/api/jobs")
    async def create_job(request: Request):
        require_auth(request)
        data = await request.json()
        url = (data or {}).get("url", "")
        with Store(db_path) as st:
            orch = Orchestrator(st, out_dir)
            try:
                job = orch.add(url)
            except Exception as e:  # noqa: BLE001 (unsafe/invalid url)
                raise HTTPException(400, str(e)) from e
        opts = {}
        if data.get("format"):
            opts["format_sel"] = data["format"]
        if data.get("audio"):
            opts["audio_only"] = True
        if "ensure_arabic" in data:  # the page sends an explicit on/off
            opts["ensure_arabic"] = data["ensure_arabic"] is True
        if data.get("embed_subs"):
            opts["subtitles"] = opts["embed_subs"] = True
        if data.get("thumbnail"):
            opts["thumbnail"] = True
        if data.get("max_height"):
            try:
                opts["max_height"] = int(data["max_height"])
            except (TypeError, ValueError):
                pass
        if data.get("dual_burn"):            # selector "both" -> Arabic (bottom) + English (top)
            opts["dual_burn"] = "ar+en"
        if data.get("burn") or data.get("dual_burn"):
            opts["burn"] = True
        if data.get("burn_lang"):            # selector "ar"/"en" -> which single language to burn
            opts["burn_lang"] = str(data["burn_lang"])
        for k in ("ar_normalize", "ar_digits"):
            if data.get(k):
                opts[k] = True
        style = _style_from(data)
        if style:
            opts["sub_style"] = style
        for k in ("cookies", "proxy", "name"):
            if data.get(k):
                opts[k] = data[k]
        ev = threading.Event()
        cancels[job.id] = ev

        def _work():
            # Persist live progress (run() only saves on state transitions) so the
            # SSE stream shows a moving bar + speed/ETA. Throttled to ~2 writes/sec.
            import time
            with Store(db_path) as st2:
                last = [0.0]

                def _persist(_pev):
                    now = time.monotonic()
                    if now - last[0] >= 0.5:
                        last[0] = now
                        st2.save(job)

                Orchestrator(st2, out_dir).run(job, opts, on_progress=_persist, cancel=ev)

        threading.Thread(target=_work, daemon=True).start()
        return JSONResponse(job.to_dict())

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, request: Request):
        require_auth(request)
        ev = cancels.get(job_id)
        if ev:
            ev.set()
        return {"ok": True}

    app.state.token = token
    app.state.port = port
    return app
