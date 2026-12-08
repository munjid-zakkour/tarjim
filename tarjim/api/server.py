"""FastAPI app for the local Web UI.

Security (audit M1):
  * bound to 127.0.0.1 by default (see the `web` CLI command);
  * every /api/* call needs the per-session token (constant-time compare);
  * Host and Origin must be loopback — DNS-rebinding / cross-site defense;
  * strict Content-Security-Policy (no inline scripts) + hardening headers.
"""
from __future__ import annotations

import asyncio
import glob
import json
import re
import secrets
import threading
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)

from ..core import subs as _subs
from ..core.burn import ass_colour
from ..core.job import JobState
from ..core.orchestrator import _TRUE, Orchestrator, _find_video, _sub_lang_of
from ..core.subscriptions import ytdlp_probe
from ..security import OutsideRoot, resolve_within_root, validate_clip
from ..store import Store, default_db_path
from .page import APP_JS, FAVICON_SVG, render_index


def _list_srts(job) -> dict[str, Path]:
    """The completed job's .srt sidecars, by filename (next to the video)."""
    video = _find_video(job.files)
    if video:
        return {s.name: s for s in sorted(video.parent.glob(glob.escape(video.stem) + ".*.srt"))
                if s.exists()}
    return {Path(f).name: Path(f) for f in job.files
            if f.endswith(".srt") and Path(f).exists()}


_LANGS = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*(,[A-Za-z0-9][A-Za-z0-9_\-]*)*")  # never "-x"


_PLACES = {"soft", "file", "both", "burn"}


def _place_tracks(tracks: list, opts: dict) -> None:
    """Per-track placement from the picker: soft (inside the video, can be hidden),
    file (.srt next to it), both, or burn (into the picture; first two = bottom+top)."""
    ok = [t for t in tracks if isinstance(t, dict) and t.get("place") in _PLACES
          and _LANGS.fullmatch(str(t.get("lang") or ""))]
    if not ok:
        return
    langs = [str(t["lang"]) for t in ok]
    opts.update(subtitles=True, sub_langs=",".join(langs))
    if any(t.get("auto") for t in ok):
        opts["auto_subs"] = True
    soft = [str(t["lang"]) for t in ok if t["place"] in ("soft", "both")]
    if soft:
        opts.update(embed_subs=True, soft_langs=soft)
    opts["file_langs"] = [str(t["lang"]) for t in ok if t["place"] in ("file", "both")]
    burn = [str(t["lang"]) for t in ok if t["place"] == "burn"][:2]
    if burn:
        opts["burn"] = True
        if len(burn) == 2:
            opts["dual_burn"] = "+".join(burn)
        else:
            opts["burn_lang"] = burn[0]


_DUAL = re.compile(r"[a-z]{2,3}\+[a-z]{2,3}(,[a-z]{2,3}\+[a-z]{2,3}){0,4}")
_CODE = re.compile(r"[a-z]{2,3}")
_HTTP = re.compile(r"https?://\S+", re.I)


def _num(data: dict, key: str, cast, lo, hi):
    """data[key] as a number clamped to [lo, hi]; None when missing/invalid."""
    if data.get(key) in (None, ""):
        return None
    try:
        return min(max(cast(data[key]), lo), hi)
    except (TypeError, ValueError, OverflowError):
        return None


def _vidsub_opts(data: dict, opts: dict) -> None:
    """vidsub-web parity controls (all optional, all validated/clamped)."""
    if data.get("whisper"):                       # mode auto: none -> Whisper, then burn
        opts.update(whisper=True, burn=True)
    dual = str(data.get("dual") or "").lower().replace(" ", "")
    if dual and _DUAL.fullmatch(dual):            # merged bilingual tracks, e.g. ar+en
        opts.update(dual=dual, subtitles=True)
    for key, cast, lo, hi in (("crf", int, 0, 51), ("max_size", float, 1, 100_000),
                              ("sub_offset", float, -3600, 3600)):
        v = _num(data, key, cast, lo, hi)
        if v is not None:
            opts[key] = v
    if data.get("clip"):
        try:
            opts["clip"] = validate_clip(data["clip"])
        except Exception:  # noqa: BLE001 (bad range -> ignored, like other bad values)
            pass
    sb = data.get("sponsorblock")
    if sb in ("mark", "remove"):
        opts[f"sponsorblock_{sb}"] = True
    if data.get("clean_subs"):
        opts["clean_subs"] = True
    if data.get("hw"):
        opts["hwaccel"] = "auto"
    elif _num(data, "crf", int, 0, 51) is not None:
        opts["hwaccel"] = "cpu"      # a typed CRF asks for x264 (macOS burns default to hardware)
    if data.get("archive"):
        from ..store import app_data_dir
        opts["archive"] = str(app_data_dir() / "archive.txt")


def _opts_from(data: dict) -> dict:
    """Engine options from a create/retry request body (page controls → opts)."""
    from ..core.presets import BUILTIN
    opts: dict = dict(BUILTIN.get(str(data.get("preset") or ""), {}))   # page controls win
    if data.get("format"):
        opts["format_sel"] = data["format"]
    if data.get("audio"):
        opts["audio_only"] = True
    if "ensure_arabic" in data:  # the page sends an explicit on/off
        opts["ensure_arabic"] = data["ensure_arabic"] is True
    gen = str(data.get("gen_langs") or "").lower().replace(" ", "")
    if gen and len(gen) <= 40 and re.fullmatch(r"[a-z]{2,3}(,[a-z]{2,3})*", gen):
        opts["gen_langs"] = gen
    if data.get("embed_subs"):
        opts["subtitles"] = opts["embed_subs"] = True
    tracks = data.get("tracks")
    if isinstance(tracks, list) and tracks:
        _place_tracks(tracks[:50], opts)
    langs = str(data.get("sub_langs") or "")
    if "sub_langs" not in opts and langs and len(langs) <= 200 and _LANGS.fullmatch(langs):
        opts["subtitles"], opts["sub_langs"] = True, langs
        if data.get("auto_subs"):
            opts["auto_subs"] = True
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
    if data.get("ar_normalize"):
        opts["ar_normalize"] = True
    _vidsub_opts(data, opts)
    style = _style_from(data)
    if style:
        opts["sub_style"] = style
    for k in ("proxy", "name"):
        if data.get(k):
            opts[k] = str(data[k])
    if data.get("cookies") and _BROWSER.fullmatch(str(data["cookies"])):
        opts["cookies"] = str(data["cookies"])    # yt-dlp --cookies-from-browser BROWSER[:PROFILE]
    return opts


_BROWSER = re.compile(r"(brave|chrome|chromium|edge|firefox|opera|safari|vivaldi|whale)"
                      r"(:[\w .-]{1,64})?", re.I)            # a profile NAME, never a path
_STYLE_RANGE = {"font_size": (8, 200), "margin_v": (0, 1000), "outline": (0.0, 20.0),
                "shadow": (0.0, 10.0), "font_size_top": (8, 200)}


_MAX_ITEMS = 500


def _expand(kind: str, data: dict) -> list[tuple[str, dict]]:
    """playlist / batch / course -> [(url, per-item opts)]. Course manifests from the
    web give only video URLs + http(s) subtitle URLs: no options, no output folder, no
    local paths (those stay CLI-only)."""
    if kind == "playlist":
        from ..core.subscriptions import ytdlp_list_entries
        urls = [u for _, u in ytdlp_list_entries(str(data.get("url") or ""))]
        if data.get("reverse"):
            urls.reverse()
        limit = _num(data, "limit", int, 1, _MAX_ITEMS)
        return [(u, {}) for u in urls[:limit or _MAX_ITEMS]]
    if kind == "batch":
        lines = str(data.get("text") or "")[:200_000].splitlines()
        urls = [x.strip() for x in lines if x.strip() and not x.strip().startswith("#")]
        return [(u, {}) for u in list(dict.fromkeys(urls))[:_MAX_ITEMS]]
    if kind == "course":
        raw = json.loads(str(data.get("text") or "")[:1_000_000])
        lectures = raw if isinstance(raw, list) else (raw.get("lectures") or raw.get("items") or [])
        out = []
        for lec in lectures[:_MAX_ITEMS] if isinstance(lectures, list) else []:
            lec = {"video": lec} if isinstance(lec, str) else lec
            if not isinstance(lec, dict):
                continue
            url = str(lec.get("video") or lec.get("url") or "")
            subs = lec.get("subs") or lec.get("subtitles") or {}
            sf = [f"{k}={v}" for k, v in (subs.items() if isinstance(subs, dict) else [])
                  if _CODE.fullmatch(str(k)) and _HTTP.fullmatch(str(v))]
            out.append((url, {"sub_file": sf, "burn": True} if sf else {}))
        return out
    raise ValueError(f"unknown job type: {kind}")


def _style_from(data: dict) -> dict:
    """Burn style dict from the page's style controls (bad values ignored)."""
    style: dict = {}
    if data.get("sub_color"):
        style["primary_colour"] = ass_colour(data["sub_color"])
    if data.get("sub_font"):
        style["font"] = str(data["sub_font"])
    if data.get("sub_outline_color"):
        style["outline_colour"] = ass_colour(data["sub_outline_color"])
    for src, dst, cast in (("sub_size", "font_size", int), ("sub_margin", "margin_v", int),
                           ("sub_outline", "outline", float), ("sub_shadow", "shadow", float),
                           ("sub_size_top", "font_size_top", int)):
        if data.get(src) not in (None, ""):
            try:
                lo, hi = _STYLE_RANGE[dst]
                style[dst] = min(max(cast(data[src]), lo), hi)
            except (TypeError, ValueError, OverflowError):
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


def _job_dicts(db_path, annotate=None) -> list[dict]:
    with Store(db_path) as st:
        out = []
        for j in st.list():
            d = j.to_dict()
            if annotate:
                d.update(annotate(j))
            out.append(d)
    return out


def _events_payload(db_path, annotate=None) -> str:
    """One Server-Sent-Events frame: the current job list."""
    jobs = _job_dicts(db_path, annotate)
    return "data: " + json.dumps({"jobs": jobs}, ensure_ascii=False) + "\n\n"


_LOGIN_PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tarjim</title>
<body style="font-family:system-ui;max-width:22rem;margin:4rem auto;padding:0 1rem">
<h1>ترجِم · Tarjim</h1><form method="post" action="/login">
<label>كلمة المرور · Password<br><input type="password" name="password" autofocus
style="width:100%;padding:.5rem;margin:.5rem 0"></label>
<button style="padding:.5rem 1rem">دخول · Sign in</button>{err}</form></body></html>"""


def create_app(out_dir: str = ".", token: str | None = None,
               db_path=None, port: int = 8770, password: str | None = None) -> FastAPI:
    """``password`` is the LAN mode (``tarjim web --allow-lan --password``): any Host is
    accepted, and the page needs a sign-in (a cookie) unless the URL has the token."""
    token = token or secrets.token_urlsafe(24)
    db_path = db_path if db_path is not None else default_db_path()
    with Store(db_path) as st:   # jobs a closed/crashed run left "downloading" forever
        st.fail_orphans()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    cancels: dict[str, threading.Event] = {}
    burning: set[str] = set()   # job ids whose subtitles are being (re)burned
    burn_info: dict[str, str] = {}   # job id -> "37% · 2.1x · ETA 1:20" for a re-burn
    burn_stops: dict[str, threading.Event] = {}   # job id -> cancel event of its re-burn
    jobopts: dict[str, dict] = {}   # job id -> opts, so retry re-runs with the same settings
                                    # (in-memory; after a restart retry uses the job's stored opts)
    # --- scheduler: cap concurrency so jobs queue, and can be paused / reordered ---
    sched = threading.Lock()
    order: list[str] = []       # queued job ids, in the order they'll start
    running: set[str] = set()   # job ids whose worker thread is live
    paused: set[str] = set()    # job ids the user is holding (skipped by the scheduler)
    holds: set[str] = set()     # running jobs told to stop for a pause (keep .part, re-queue)

    def _max_concurrent() -> int:
        with Store(db_path) as st:
            try:
                return max(1, int(st.get_setting("max_concurrent") or 3))
            except (TypeError, ValueError):
                return 3

    def check_host_origin(request: Request) -> None:
        if password:   # LAN: the password/token gate replaces the loopback-Host check
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                raise HTTPException(403, "cross-origin rejected")
            return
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
        resp.headers.setdefault("Content-Security-Policy", _CSP)   # the login page sets its own
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        return resp

    def _login(err: str = "", status: int = 401) -> HTMLResponse:
        return HTMLResponse(_LOGIN_PAGE.format(err=err), status_code=status, headers={
            "Content-Security-Policy": _CSP.replace("form-action 'none'", "form-action 'self'")})

    @app.post("/login")
    async def login(request: Request):
        check_host_origin(request)
        if not password:
            raise HTTPException(404)
        from urllib.parse import parse_qs
        body = (await request.body())[:4096].decode("utf-8", "replace")
        given = (parse_qs(body).get("password") or [""])[0]
        if not secrets.compare_digest(given.encode(), password.encode()):
            await asyncio.sleep(1)    # slows password guessing on the LAN
            return _login('<p style="color:#c00">كلمة مرور خاطئة · Wrong password</p>')
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie("tarjim_auth", token, httponly=True, samesite="strict")
        return resp

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        check_host_origin(request)
        if password and not any(secrets.compare_digest(t.encode(), token.encode()) for t in (
                request.cookies.get("tarjim_auth") or "",
                request.query_params.get("token") or "")):
            return _login()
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
        return {"jobs": _job_dicts(db_path, _annotate)}

    @app.get("/api/events")
    def events(request: Request):
        require_auth(request)  # EventSource sends the token via ?token=

        stopping = getattr(request.app.state, "stopping", lambda: False)

        async def gen():
            last, idle = None, 0
            while not stopping() and not await request.is_disconnected():  # Ctrl+C ends it cleanly
                frame = _events_payload(db_path, _annotate)
                if frame != last:              # only push changes: the browser re-renders less
                    last, idle = frame, 0
                    yield frame
                elif (idle := idle + 1) >= 15:  # keep-alive comment so proxies keep the stream
                    idle = 0
                    yield ": ping\n\n"
                await asyncio.sleep(1.0)
        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/formats")
    def formats(request: Request):
        require_auth(request)
        url = request.query_params.get("url", "")
        try:
            info = ytdlp_probe(url)   # one request: qualities + subtitle tracks
            return {"heights": info["heights"], "subtitles": info["subtitles"],
                    "title": info["title"]}
        except Exception as e:  # noqa: BLE001 (bad/unsafe url or probe failure)
            raise HTTPException(400, str(e)) from e

    def _annotate(job) -> dict:
        waiting = job.id in order and job.id not in paused and job.id not in running
        pos = ([i for i in order if i not in paused].index(job.id) + 1
               if waiting else None)
        return {"burning": job.id in burning, "burn_info": burn_info.get(job.id, ""),
                "paused": job.id in paused,
                "waiting": waiting, "pos": pos}

    def _run_job(job, opts: dict) -> None:
        """Worker body: run the job, throttle-saving progress, then free the slot."""
        ev = cancels[job.id]

        def _work():
            import time
            paused_stop = False
            try:
                with Store(db_path) as st2:
                    last = [0.0]

                    def _persist(pev):
                        now = time.monotonic()
                        # stage changes (and ffmpeg's ~2/s ticks) always; downloads throttled
                        if pev.stage == "postprocessing" or now - last[0] >= 0.5:
                            last[0] = now
                            st2.save(job)

                    Orchestrator(st2, out_dir).run(job, opts, on_progress=_persist, cancel=ev)
                    if job.id in holds and job.state == JobState.CANCELED:
                        paused_stop = True        # a pause stopped it (not a real cancel)
                        job.state = JobState.QUEUED   # hold as QUEUED so resume can re-run it
                        st2.save(job)
            finally:
                with sched:
                    running.discard(job.id)
                    holds.discard(job.id)
                    if paused_stop and job.id not in order:
                        order.append(job.id)      # keep it queued (held) for resume
                _pump()

        threading.Thread(target=_work, daemon=True).start()

    def _pump() -> None:
        """Start as many queued, un-paused jobs as the concurrency cap allows."""
        maxc = _max_concurrent()
        while True:
            with sched:
                if len(running) >= maxc:
                    return
                nxt = next((i for i in order if i not in paused), None)
                if nxt is None:
                    return
                order.remove(nxt)
                running.add(nxt)
            with Store(db_path) as st:
                job = st.get(nxt)
            if job is None:          # vanished (removed) — drop and keep going
                with sched:
                    running.discard(nxt)
                continue
            _run_job(job, jobopts.get(nxt, {}))

    def _enqueue(job, opts: dict) -> None:
        cancels[job.id] = threading.Event()
        jobopts[job.id] = opts
        with sched:
            order.append(job.id)
        _pump()

    def _forget(job_id: str) -> None:
        cancels.pop(job_id, None)
        jobopts.pop(job_id, None)
        burning.discard(job_id)
        with sched:
            if job_id in order:
                order.remove(job_id)
            running.discard(job_id)
            paused.discard(job_id)
            holds.discard(job_id)

    @app.post("/api/jobs")
    async def create_job(request: Request):
        require_auth(request)
        data = await request.json()
        if not isinstance(data, dict):
            raise HTTPException(400, "expected a JSON object")
        kind = str(data.get("kind") or "single")
        if kind != "single":
            return JSONResponse(await _create_many(kind, data))
        url = data.get("url", "")
        with Store(db_path) as st:
            orch = Orchestrator(st, out_dir)
            try:
                job = orch.add(url)
            except Exception as e:  # noqa: BLE001 (unsafe/invalid url)
                raise HTTPException(400, str(e)) from e
        _enqueue(job, _opts_from(data))
        return JSONResponse(job.to_dict())

    async def _create_many(kind: str, data: dict) -> dict:
        """Queue every item of a playlist / batch / course with the shared options."""
        from ..core.batch import number_prefix, number_shared_names
        try:   # playlist listing runs yt-dlp: keep it off the event loop
            items = await asyncio.to_thread(_expand, kind, data)
        except Exception as e:  # noqa: BLE001 (bad JSON / unsafe url / listing failed)
            raise HTTPException(400, str(e)) from e
        if not items:
            raise HTTPException(400, "nothing to download")
        base = _opts_from(data)
        start = _num(data, "start_number", int, 0, 100_000)
        made, errors = [], []
        with Store(db_path) as st:
            orch = Orchestrator(st, out_dir)
            for i, (url, extra) in enumerate(items):
                try:
                    job = orch.add(url)
                except Exception as e:  # noqa: BLE001 (one bad line must not sink the rest)
                    errors.append({"url": str(url)[:200], "error": str(e)})
                    continue
                opts = {**base, **extra}
                if data.get("number"):
                    opts["name_prefix"] = number_prefix(i, 1 if start is None else start, len(items))
                made.append((job, opts))
        number_shared_names([o for _, o in made], 1 if start is None else start)
        for job, opts in made:
            _enqueue(job, opts)
        return {"queued": len(made), "errors": errors}

    @app.post("/api/quit")
    def quit_server(request: Request):
        """Stop `tarjim web` (the desktop app has no terminal to press Ctrl+C in).
        Interrupted downloads resume on the next start."""
        require_auth(request)
        stop = getattr(request.app.state, "request_stop", None)
        if stop is None:
            raise HTTPException(404, "not available")
        stop()
        return {"ok": True}

    @app.post("/api/stylecard")
    async def stylecard(request: Request):
        """Render the burn style on a sample frame (no download) -> PNG data URL."""
        import base64
        import tempfile

        from ..core import burn as burn_mod
        require_auth(request)
        data = await request.json()
        if not isinstance(data, dict):
            raise HTTPException(400, "expected a JSON object")
        style = _style_from(data) or None
        ar = str(data.get("sample") or "")[:200] or None
        en = str(data.get("sample_en") or "")[:200] or None

        def render() -> bytes | None:
            with tempfile.TemporaryDirectory(prefix="tarjim_card_") as td:
                png = Path(td) / "card.png"
                ok = burn_mod.render_style_card(png, style, ar_text=ar, en_text=en,
                                                dual=bool(data.get("dual")))
                return png.read_bytes() if ok else None
        png = await asyncio.to_thread(render)
        if not png:
            raise HTTPException(500, "could not render (ffmpeg with libass needed — tarjim doctor)")
        return {"png": "data:image/png;base64," + base64.b64encode(png).decode()}

    @app.get("/api/fonts")
    def fonts(request: Request):
        from ..core import burn as burn_mod
        require_auth(request)
        names = ([burn_mod.BUNDLED_FONT] if burn_mod.BUNDLED_FONTS_DIR.is_dir() else [])
        return {"fonts": list(dict.fromkeys(names + burn_mod.arabic_fonts_installed()))}

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, request: Request):
        require_auth(request)
        with sched:
            queued = job_id in order and job_id not in running
            if queued:
                order.remove(job_id)
        if queued:          # not started yet — cancel it outright
            paused.discard(job_id)
            with Store(db_path) as st:
                job = st.get(job_id)
                if job and job.state not in (JobState.COMPLETED, JobState.CANCELED):
                    job.state = JobState.CANCELED
                    st.save(job)
        else:
            ev = cancels.get(job_id)
            if ev:
                ev.set()
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/burn/cancel")
    def cancel_burn(job_id: str, request: Request):
        """Stop the subtitle editor's re-burn (the downloaded video is untouched)."""
        require_auth(request)
        ev = burn_stops.get(job_id)
        if ev:
            ev.set()
        return {"ok": bool(ev)}

    @app.post("/api/jobs/{job_id}/pause")
    def pause_job(job_id: str, request: Request):
        require_auth(request)
        if job_id not in order and job_id not in running:
            raise HTTPException(409, "only a queued or running job can be paused")
        paused.add(job_id)
        ev = cancels.get(job_id)
        if job_id in running and ev:   # stop the download; .part is kept for resume
            holds.add(job_id)
            ev.set()
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/resume")
    def resume_job(job_id: str, request: Request):
        require_auth(request)
        paused.discard(job_id)
        with sched:
            if job_id not in order and job_id not in running:
                order.append(job_id)
        _pump()
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/move")
    async def move_job(job_id: str, request: Request):
        require_auth(request)
        data = await request.json() or {}
        step = -1 if str(data.get("dir")) == "up" else 1   # up = starts sooner
        with sched:
            if job_id not in order:
                raise HTTPException(409, "only a waiting job can be reordered")
            i = order.index(job_id)
            j = max(0, min(len(order) - 1, i + step))
            order.insert(j, order.pop(i))
        return {"ok": True}

    _TERMINAL = {"completed", "failed", "canceled"}

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            old = st.get(job_id)
            if not old:
                raise HTTPException(404, "no such job")
            if old.state.value not in ("failed", "canceled"):
                raise HTTPException(409, "only a failed or canceled job can be retried")
            opts = (jobopts.get(job_id) or old.opts   # old.opts: settings kept across restarts
                    or ({"format_sel": old.format_sel} if old.format_sel else {}))
            try:
                job = Orchestrator(st, out_dir).add(old.url)
            except Exception as e:  # noqa: BLE001 (url no longer valid)
                raise HTTPException(400, str(e)) from e
            st.delete(job_id)       # replace the old card with the fresh run
        _forget(job_id)
        _enqueue(job, dict(opts))
        return JSONResponse(job.to_dict())

    @app.post("/api/jobs/{job_id}/remove")
    def remove_job(job_id: str, request: Request):
        require_auth(request)
        ev = cancels.get(job_id)
        if ev:                      # stop it first if it's still running
            ev.set()
        with Store(db_path) as st:
            ok = st.delete(job_id)
        _forget(job_id)
        return {"ok": ok}

    @app.post("/api/jobs/clear")
    def clear_jobs(request: Request):
        require_auth(request)
        removed = 0
        with Store(db_path) as st:
            for j in st.list():
                if j.state.value in _TERMINAL and st.delete(j.id):
                    removed += 1
                    _forget(j.id)
        return {"ok": True, "removed": removed}

    def _srt_path(job_id: str, name: str) -> Path:
        """Resolve a job's sidecar by name, guarded against traversal."""
        with Store(db_path) as st:
            job = st.get(job_id)
        if not job:
            raise HTTPException(404, "no such job")
        srts = _list_srts(job)
        if name not in srts:
            raise HTTPException(404, "no such subtitle")
        try:  # defense in depth: must sit inside the output roots
            return resolve_within_root(srts[name], [out_dir, job.out_dir or out_dir])
        except OutsideRoot as e:
            raise HTTPException(403, "outside output folder") from e

    @app.get("/api/jobs/{job_id}/subs")
    def list_subs(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            job = st.get(job_id)
        if not job:
            raise HTTPException(404, "no such job")
        return {"subs": [{"name": n, "lang": _sub_lang_of(p)} for n, p in _list_srts(job).items()]}

    @app.get("/api/jobs/{job_id}/subs/{name}")
    def read_subs(job_id: str, name: str, request: Request):
        require_auth(request)
        path = _srt_path(job_id, name)
        cues = _subs.parse_srt(path.read_text(encoding="utf-8", errors="replace"))
        return {"name": name, "cues": [{"start": c.start, "end": c.end, "text": c.text}
                                       for c in cues]}

    @app.put("/api/jobs/{job_id}/subs/{name}")
    async def save_subs(job_id: str, name: str, request: Request):
        require_auth(request)
        path = _srt_path(job_id, name)
        data = await request.json()
        cues = [_subs.Cue(int(c["start"]), int(c["end"]), str(c.get("text", "")))
                for c in (data or {}).get("cues", [])]
        path.write_text(_subs.format_srt(cues), encoding="utf-8")
        return {"ok": True, "count": len(cues)}

    @app.post("/api/jobs/{job_id}/burn")
    async def burn_existing(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            job = st.get(job_id)
        if not job or not _find_video(job.files):
            raise HTTPException(404, "no downloaded video to burn")
        data = await request.json() or {}
        opts: dict = {"burn": True}
        if data.get("dual_burn"):
            opts["dual_burn"] = "ar+en"
        if data.get("burn_lang"):
            opts["burn_lang"] = str(data["burn_lang"])
        if data.get("ar_normalize"):
            opts["ar_normalize"] = True
        style = _style_from(data)
        if style:
            opts["sub_style"] = style

        stop = burn_stops[job_id] = threading.Event()

        def _work():
            burning.add(job_id)
            try:
                with Store(db_path) as st2:
                    j = st2.get(job_id)
                    def _info(label="", pct=0.0, eta=""):
                        burn_info[job_id] = "  ·  ".join(
                            x for x in (f"{pct:.0f}%" if pct else "", label,
                                        f"ETA {eta}" if eta else "") if x)

                    try:
                        burned = Orchestrator(st2, out_dir)._burn(j.files, opts,
                                                                    on_progress=_info, cancel=stop)
                    except Exception as e:  # noqa: BLE001 (a thread: show it on the job)
                        j.error = f"burn failed: {e}"
                        st2.save(j)
                        return
                    if burned:
                        j.files = [f for f in j.files if f != burned] + [burned]
                        st2.save(j)
            finally:
                burning.discard(job_id)
                burn_info.pop(job_id, None)
                if burn_stops.get(job_id) is stop:
                    burn_stops.pop(job_id, None)

        threading.Thread(target=_work, daemon=True).start()
        return {"ok": True, "burning": True}

    app.state.token = token
    app.state.port = port
    return app
