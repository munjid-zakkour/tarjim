"""FastAPI app for the local Web UI.

Security (audit M1):
  * bound to 127.0.0.1 by default (see the `web` CLI command);
  * every /api/* call needs the per-session token (constant-time compare);
  * Host and Origin must be loopback — DNS-rebinding / cross-site defense; with
    --allow-lan the password sign-in replaces the Host check and Origin must equal Host;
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
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)

from ..core import burn as burn_mod
from ..core import subs as _subs
from ..core.batch import (
    course_lectures,
    lecture_subs,
    lecture_url,
    number_prefix,
    number_shared_names,
    read_url_list,
)
from ..core.burn import make_style, pick_hwaccel
from ..core.job import JobState
from ..core.lang import LANG_CODE, is_lang, split_langs, sub_lang_of
from ..core.orchestrator import TRUTHY, Orchestrator
from ..core.subtitle_steps import find_video
from ..core.ytdlp_info import ytdlp_list_entries, ytdlp_probe
from ..security import OutsideRoot, resolve_within_root, validate_clip
from ..store import Store, archive_path, default_db_path
from .page import APP_JS, FAVICON_SVG, render_index


def _list_srts(job) -> dict[str, Path]:
    """The completed job's .srt sidecars, by filename (next to the video)."""
    video = find_video(job.files)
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
    opts["auto_subs"] = any(t.get("auto") for t in ok)   # exactly the tracks picked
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


_PAIR = rf"{LANG_CODE.pattern}\+{LANG_CODE.pattern}"
_DUAL = re.compile(rf"{_PAIR}(,{_PAIR}){{0,4}}")   # up to five merged pairs: ar+en,ar+fr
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
    hw = pick_hwaccel(bool(data.get("hw")), _num(data, "crf", int, 0, 51))
    if hw:
        opts["hwaccel"] = hw
    # skip what was downloaded before unless the page asks to download it again
    if data.get("archive") or not data.get("redownload"):
        opts["archive"] = str(archive_path())
    else:
        opts["overwrite"] = True


def _archive_default(st: Store, data: dict) -> None:
    """`tarjim config archive off` makes the page download again by default, as in the CLI."""
    if st.get_setting("archive") == "off" and not data.get("archive"):
        data["redownload"] = True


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
    gen = split_langs(data.get("gen_langs"))
    if gen and all(map(is_lang, gen)) and len(",".join(gen)) <= 40:
        opts["gen_langs"] = ",".join(gen)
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
    _burn_opts(data, opts)
    _vidsub_opts(data, opts)
    for k in ("proxy", "name"):
        if data.get(k):
            opts[k] = str(data[k])
    if data.get("cookies") and _BROWSER.fullmatch(str(data["cookies"])):
        opts["cookies"] = str(data["cookies"])    # yt-dlp --cookies-from-browser BROWSER[:PROFILE]
    return opts


_BROWSER = re.compile(r"(brave|chrome|chromium|edge|firefox|opera|safari|vivaldi|whale)"
                      r"(:[\w .-]{1,64})?", re.I)            # a profile NAME, never a path
_MAX_ITEMS = 500


def _expand(kind: str, data: dict) -> list[tuple[str, dict]]:
    """playlist / batch / course -> [(url, per-item opts)]. Course manifests from the
    web give only video URLs + http(s) subtitle URLs: no options, no output folder, no
    local paths (those stay CLI-only)."""
    if kind == "playlist":
        urls = [u for _, u in ytdlp_list_entries(str(data.get("url") or ""))]
        if data.get("reverse"):
            urls.reverse()
        limit = _num(data, "limit", int, 1, _MAX_ITEMS)
        return [(u, {}) for u in urls[:limit or _MAX_ITEMS]]
    if kind == "batch":
        urls = read_url_list(str(data.get("text") or "")[:200_000])
        return [(u, {}) for u in list(dict.fromkeys(urls))[:_MAX_ITEMS]]
    if kind == "course":
        out = []
        for lec in course_lectures(json.loads(str(data.get("text") or "")[:1_000_000]))[:_MAX_ITEMS]:
            # web: only lang=http(s) URL pairs, never local paths
            sf = [s for s in lecture_subs(lec) if is_lang(s.partition("=")[0])
                  and _HTTP.fullmatch(s.partition("=")[2])]
            o = {"sub_file": sf, "burn": True} if sf else {}
            if isinstance(lec.get("name"), str) and lec["name"].strip():
                o["name"] = lec["name"].strip()[:200]   # engines sanitize it into a file name
            out.append((lecture_url(lec), o))
        return out
    raise ValueError(f"unknown job type: {kind}")


def _style_from(data: dict) -> dict:
    """Burn style dict from the page's style controls (same rules as the CLI flags)."""
    return make_style(font=data.get("sub_font"), size=data.get("sub_size"),
                      size_top=data.get("sub_size_top"), colour=data.get("sub_color"),
                      outline_colour=data.get("sub_outline_color"), outline=data.get("sub_outline"),
                      shadow=data.get("sub_shadow"), margin=data.get("sub_margin"))


def _burn_opts(data: dict, opts: dict) -> dict:
    """Which subtitles to burn and how (page selector + style), shared by new jobs and re-burns."""
    if data.get("dual_burn"):            # selector "both" -> Arabic (bottom) + English (top)
        opts["dual_burn"] = "ar+en"
    if data.get("burn") or data.get("dual_burn"):
        opts["burn"] = True
    if data.get("burn_lang"):            # selector "ar"/"en" -> which single language to burn
        opts["burn_lang"] = str(data["burn_lang"])
    if data.get("ar_normalize"):
        opts["ar_normalize"] = True
    style = _style_from(data)
    if style:
        opts["sub_style"] = style
    return opts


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


_NOT_SHOWN = ("opts", "engine_cmd_redacted", "pid", "run")   # the page never reads these


def _events_frame(db_path, annotate=None, prev: dict | None = None) -> tuple[str | None, dict]:
    """One Server-Sent-Events frame and the state it leaves. The first frame (``prev`` None)
    has every job; later ones only the jobs that changed, the removed ids, and the order
    when it moved (None when nothing did), so a busy list isn't resent every second."""
    jobs = [{k: v for k, v in d.items() if k not in _NOT_SHOWN} for d in _job_dicts(db_path, annotate)]
    now = {"order": [j["id"] for j in jobs], "jobs": {j["id"]: j for j in jobs}}
    if prev is None:
        msg: dict = {"jobs": jobs}
    else:
        msg = {k: v for k, v in {
            "changed": [j for j in jobs if prev["jobs"].get(j["id"]) != j],
            "removed": [i for i in prev["jobs"] if i not in now["jobs"]],
            "order": now["order"] if now["order"] != prev["order"] else None}.items() if v}
        if not msg:
            return None, now
    return "data: " + json.dumps(msg, ensure_ascii=False) + "\n\n", now


_LOGIN_PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tarjim</title>
<body style="font-family:system-ui;max-width:22rem;margin:4rem auto;padding:0 1rem">
<h1>ترجِم · Tarjim</h1><form method="post" action="/login">
<label>كلمة المرور · Password<br><input type="password" name="password" autofocus
style="width:100%;padding:.5rem;margin:.5rem 0"></label>
<button style="padding:.5rem 1rem">دخول · Sign in</button>{err}</form></body></html>"""

_LINK_PAGE = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tarjim</title>
<body style="font-family:system-ui;max-width:26rem;margin:4rem auto;padding:0 1rem;line-height:1.7">
<h1>ترجِم · Tarjim</h1>
<p>افتح ترجِم من الرابط الذي طبعه الأمر <code dir="ltr">tarjim web</code>، أو من تطبيق ترجِم. يكفي ذلك مرة واحدة بعد كل تشغيل.</p>
<p lang="en" dir="ltr">Open Tarjim with the link that <code>tarjim web</code> printed, or from the Tarjim app.
Once after each start is enough.</p></body></html>"""


def create_app(out_dir: str = ".", token: str | None = None,
               db_path=None, port: int = 8770, password: str | None = None) -> FastAPI:
    """The page carries the API token, so it needs the token itself (the link `tarjim web`
    opens) or the cookie that link left. ``password`` is the LAN mode (``tarjim web
    --allow-lan --password``): any Host is accepted, and a sign-in gives the cookie too."""
    token = token or secrets.token_urlsafe(24)
    db_path = db_path if db_path is not None else default_db_path()
    with Store(db_path) as st:   # jobs a closed/crashed run left "downloading" forever
        st.fail_orphans()
    cookie = f"tarjim_auth_{port}"   # cookies ignore the port: two servers must not share one
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    cancels: dict[str, threading.Event] = {}
    burning: set[str] = set()   # job ids whose subtitles are being (re)burned
    burn_info: dict[str, str] = {}   # job id -> "37% · 2.1x · ETA 1:20" for a re-burn
    burn_stops: dict[str, threading.Event] = {}   # job id -> cancel event of its re-burn
    # the UI's copy of each job's thumbnail, named by job id (never inside the output folder)
    thumbs_dir = Path(db_path).parent / "thumbs"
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

    async def json_object(request: Request) -> dict:
        try:
            data = await request.json()
        except (ValueError, RecursionError) as e:   # not JSON, not UTF-8, nested too deep
            raise HTTPException(400, "malformed JSON") from e
        if not isinstance(data, dict):
            raise HTTPException(400, "expected a JSON object")
        return data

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

    login_lock = asyncio.Lock()   # one password check at a time, so parallel guesses wait too

    @app.post("/login")
    async def login(request: Request):
        check_host_origin(request)
        if not password:
            raise HTTPException(404)
        body = (await request.body())[:4096].decode("utf-8", "replace")
        given = (parse_qs(body).get("password") or [""])[0]
        async with login_lock:
            ok = secrets.compare_digest(given.encode(), password.encode())
            if not ok:
                await asyncio.sleep(1)    # at most one wrong guess per second, server-wide
        if not ok:
            return _login('<p style="color:#c00">كلمة مرور خاطئة · Wrong password</p>')
        return _remember(RedirectResponse("/", status_code=303))

    def _remember(resp):
        """Lax, not strict: the browser extension opens the page too. The cookie only shows the
        page, which other sites can't read or frame; the API wants the token itself."""
        resp.set_cookie(cookie, token, httponly=True, samesite="lax", max_age=30 * 86400)
        return resp

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        check_host_origin(request)
        if not any(secrets.compare_digest(t.encode(), token.encode()) for t in (
                request.cookies.get(cookie) or "",
                request.query_params.get("token") or "")):
            return _login() if password else HTMLResponse(_LINK_PAGE, status_code=401)
        with Store(db_path) as st:
            ensure_ar = (st.get_setting("ensure_arabic") or "") in TRUTHY
        return _remember(HTMLResponse(render_index(
            token, ensure_arabic=ensure_ar, theme=request.cookies.get("tarjim_theme"),
            colors=request.cookies.get("tarjim_colors"), lang=request.cookies.get("tarjim_lang"))))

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
            state, idle = None, 0
            while not stopping() and not await request.is_disconnected():  # Ctrl+C ends it cleanly
                frame, state = await asyncio.to_thread(_events_frame, db_path, _annotate, state)
                if frame:                      # only push changes: the browser re-renders less
                    idle = 0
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

    _THUMB_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                    "webp": "image/webp"}

    def _thumb_of(job_id: str) -> Path | None:
        if not re.fullmatch(r"[\w-]{1,64}", job_id):   # a file name in thumbs_dir, nothing else
            return None
        for ext in _THUMB_TYPES:
            p = thumbs_dir / f"{job_id}.{ext}"
            if p.is_file():
                return p
        return None

    def _annotate(job) -> dict:
        with sched:   # a consistent view: order can change between the check and .index()
            waiting = job.id in order and job.id not in paused and job.id not in running
            pos = ([i for i in order if i not in paused].index(job.id) + 1
                   if waiting else None)
            is_paused = job.id in paused
        return {"burning": job.id in burning, "burn_info": burn_info.get(job.id, ""),
                "thumb": _thumb_of(job.id) is not None,
                "reburn": not job.opts.get("burned_only"),
                "paused": is_paused,
                "waiting": waiting, "pos": pos}

    def _run_job(job, opts: dict) -> None:
        """Worker body: run the job, throttle-saving progress, then free the slot."""
        ev = cancels.setdefault(job.id, threading.Event())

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
                            st2.update(job)

                    Orchestrator(st2, out_dir, thumbs_dir=str(thumbs_dir)).run(
                        job, opts, on_progress=_persist, cancel=ev)
                    if job.id in holds and job.state == JobState.CANCELED:
                        paused_stop = True        # a pause stopped it (not a real cancel)
                        job.state = JobState.QUEUED   # hold as QUEUED so resume can re-run it
                        st2.update(job)
                    gone = st2.get(job.id) is None
                if gone:      # removed while running: drop what the run added since (its picture)
                    _forget(job.id)
            finally:
                with sched:
                    running.discard(job.id)
                    holds.discard(job.id)
                    if paused_stop:
                        cancels[job.id] = threading.Event()   # the pause's stop must not end the resumed run
                        if job.id not in order:
                            order.append(job.id)  # keep it queued (held) for resume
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
        p = _thumb_of(job_id)
        if p:   # the card is gone, so is its picture
            p.unlink(missing_ok=True)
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
        data = await json_object(request)
        kind = str(data.get("kind") or "single")
        if kind != "single":
            return JSONResponse(await _create_many(kind, data))
        url = data.get("url", "")
        with Store(db_path) as st:
            _archive_default(st, data)
            orch = Orchestrator(st, out_dir)
            try:
                job = orch.add(url)
            except Exception as e:  # noqa: BLE001 (unsafe/invalid url)
                raise HTTPException(400, str(e)) from e
        _enqueue(job, _opts_from(data))
        return JSONResponse(job.to_dict())

    async def _create_many(kind: str, data: dict) -> dict:
        """Queue every item of a playlist / batch / course with the shared options."""
        try:   # playlist listing runs yt-dlp: keep it off the event loop
            items = await asyncio.to_thread(_expand, kind, data)
        except Exception as e:  # noqa: BLE001 (bad JSON / unsafe url / listing failed)
            raise HTTPException(400, str(e)) from e
        if not items:
            raise HTTPException(400, "nothing to download")
        # up to _MAX_ITEMS database writes + queue starts: also off the event loop
        return await asyncio.to_thread(_queue_items, items, data)

    def _queue_items(items: list[tuple[str, dict]], data: dict) -> dict:
        with Store(db_path) as st:
            _archive_default(st, data)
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
        number_shared_names([o for _, o in made], 1 if start is None else start,
                            urls=[j.url for j, _ in made])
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

        require_auth(request)
        data = await json_object(request)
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
        require_auth(request)
        names = list(burn_mod.BUNDLED_FONTS) if burn_mod.BUNDLED_FONTS_DIR.is_dir() else []
        stems = burn_mod._font_stems()
        return {"fonts": list(dict.fromkeys(names + burn_mod.fonts_installed(burn_mod.ARABIC_FONTS, stems))),
                "latin": burn_mod.fonts_installed(burn_mod.LATIN_FONTS, stems),
                "popular": list(burn_mod.GOOGLE_ARABIC_FONTS)}   # free; shown even when missing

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
        with sched:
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
        with sched:
            if job_id not in paused:   # only what pause held (not any id, nor a finished job)
                raise HTTPException(409, "only a paused job can be resumed")
            paused.discard(job_id)
            if job_id not in order and job_id not in running:
                order.append(job_id)
        _pump()
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/move")
    async def move_job(job_id: str, request: Request):
        require_auth(request)
        data = await json_object(request)
        step = -1 if str(data.get("dir")) == "up" else 1   # up = starts sooner
        with sched:
            if job_id not in order:
                raise HTTPException(409, "only a waiting job can be reordered")
            i = order.index(job_id)
            j = max(0, min(len(order) - 1, i + step))
            order.insert(j, order.pop(i))
        return {"ok": True}

    _FINISHED = {JobState.COMPLETED, JobState.FAILED, JobState.CANCELED}   # cleared from the list

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            old = st.get(job_id)
            if not old:
                raise HTTPException(404, "no such job")
            if old.state not in (JobState.FAILED, JobState.CANCELED):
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
                if j.state in _FINISHED and st.delete(j.id):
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

    @app.get("/api/jobs/{job_id}/thumb")
    def job_thumb(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            job = st.get(job_id)
        p = _thumb_of(job.id) if job else None   # the stored id, not the request's text
        if not p:
            raise HTTPException(404, "no thumbnail")
        return FileResponse(p, media_type=_THUMB_TYPES[p.suffix[1:]],
                            headers={"Cache-Control": "private, max-age=300"})

    @app.get("/api/jobs/{job_id}/subs")
    def list_subs(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            job = st.get(job_id)
        if not job:
            raise HTTPException(404, "no such job")
        return {"subs": [{"name": n, "lang": sub_lang_of(p)} for n, p in _list_srts(job).items()]}

    @app.get("/api/jobs/{job_id}/subs/{name}")
    def read_subs(job_id: str, name: str, request: Request):
        require_auth(request)
        path = _srt_path(job_id, name)
        cues = _subs.parse_srt(_subs.read_sub(path))
        return {"name": name, "cues": [{"start": c.start, "end": c.end, "text": c.text}
                                       for c in cues]}

    @app.put("/api/jobs/{job_id}/subs/{name}")
    async def save_subs(job_id: str, name: str, request: Request):
        require_auth(request)
        path = _srt_path(job_id, name)
        data = await json_object(request)
        try:
            cues = [_subs.Cue(int(c["start"]), int(c["end"]), str(c.get("text", "")))
                    for c in data["cues"]]
        except (KeyError, TypeError, ValueError, AttributeError) as e:   # the file stays as it was
            raise HTTPException(400, "expected cues with start, end and text") from e
        path.write_text(_subs.format_srt(cues), encoding="utf-8")
        return {"ok": True, "count": len(cues)}

    @app.post("/api/jobs/{job_id}/burn")
    async def burn_existing(job_id: str, request: Request):
        require_auth(request)
        with Store(db_path) as st:
            job = st.get(job_id)
        if not job or not find_video(job.files):
            raise HTTPException(404, "no downloaded video to burn")
        if job.opts.get("burned_only"):   # its video already has the subtitles burned in
            raise HTTPException(409, "the original video was replaced by the burned copy")
        data = await json_object(request)
        # the job's own size cap / quality / encoder still apply to a re-burn
        opts = _burn_opts(data, {k: job.opts[k] for k in ("max_size", "crf", "hwaccel")
                                 if job.opts.get(k)} | {"burn": True})

        stop = burn_stops[job_id] = threading.Event()

        def _work():
            burning.add(job_id)
            try:
                with Store(db_path) as st2:
                    j = st2.get(job_id)
                    if j is None:     # removed before the burn started
                        return

                    def _info(label="", pct=0.0, eta=""):
                        burn_info[job_id] = "  ·  ".join(
                            x for x in (f"{pct:.0f}%" if pct else "", label,
                                        f"ETA {eta}" if eta else "") if x)

                    try:
                        burned = Orchestrator(st2, out_dir).reburn(j.files, opts,
                                                                    on_progress=_info, cancel=stop)
                    except Exception as e:  # noqa: BLE001 (a thread: show it on the job)
                        j.error = f"burn failed: {e}"
                    else:
                        if not burned:
                            return
                        j.files = [f for f in j.files if f != burned] + [burned]
                    st2.update(j)     # removed during the burn: this doesn't bring it back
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
