"""Tarjim CLI (Typer).

Commands: get · batch · list · rm · resume · subs · config · doctor · web.
``--json`` gives machine output.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import typer

from . import __version__
from .core.job import JobState
from .core.orchestrator import Orchestrator
from .core.subscriptions import SubscriptionManager
from .engines.base import ProgressEvent
from .store import Store, default_db_path

app = typer.Typer(add_completion=False, help="Tarjim — video + subtitles → MP4 (Arabic-first).")


def _store() -> Store:
    return Store()


def _sub_style(font=None, size=None, color=None, outline=None, margin=None) -> dict:
    """Build a burn style dict from CLI/web inputs (empty keys omitted)."""
    from .core.burn import ass_colour
    style: dict = {}
    if font:
        style["font"] = font
    if size:
        style["font_size"] = int(size)
    if color:
        style["primary_colour"] = ass_colour(color)
    if outline is not None:
        style["outline"] = float(outline)
    if margin is not None:
        style["margin_v"] = int(margin)
    return style


@app.command()
def get(
    url: str = typer.Argument(..., help="Video or direct media URL"),
    name: str | None = typer.Option(None, "-n", "--name"),
    fmt: str | None = typer.Option(None, "-f", "--format"),
    out: str = typer.Option(".", "-o", "--out", help="Output directory"),
    audio: bool = typer.Option(False, "--audio", help="Audio only"),
    cookies: str | None = typer.Option(None, "-c", "--cookies", help="Browser name for cookies"),
    proxy: str | None = typer.Option(None, "--proxy"),
    po_token: str | None = typer.Option(None, "--po-token", help="YouTube PO token (anti-bot)"),
    extractor_args: str | None = typer.Option(None, "--extractor-args", help="Raw yt-dlp --extractor-args (e.g. bgutil-pot provider)"),
    subs: bool = typer.Option(False, "--subs", help="Download subtitles"),
    sub_langs: str | None = typer.Option(None, "--sub-langs", help="e.g. ar,en or all"),
    embed_subs: bool = typer.Option(False, "--embed-subs", help="Mux subtitles as a selectable track"),
    auto_subs: bool = typer.Option(False, "--auto-subs", help="Include auto-generated subs"),
    burn: bool = typer.Option(False, "--burn", help="Burn subtitles into the video (Arabic shaping)"),
    burn_lang: str | None = typer.Option(None, "--burn-lang", help="Language to burn (default: ar, else first)"),
    dual_burn: str | None = typer.Option(None, "--dual-burn", help="Burn two languages, e.g. ar+en (bottom+top)"),
    crf: int | None = typer.Option(None, "--crf", help="Burn quality (lower = better, default 18)"),
    max_size: float | None = typer.Option(None, "--max-size", help="Cap burned file size in MB"),
    max_height: int | None = typer.Option(None, "--max-height", help="Resolution cap, e.g. 1080 or 720"),
    clean_subs: bool = typer.Option(False, "--clean-subs", help="Drop [Music]/(Applause) and tags before burning"),
    sub_offset: float | None = typer.Option(None, "--sub-offset", help="Shift subtitles by seconds (e.g. -1.5)"),
    sub_font: str | None = typer.Option(None, "--sub-font", help="Burned subtitle font (needs Arabic glyphs)"),
    sub_size: int | None = typer.Option(None, "--sub-size", help="Burned subtitle font size"),
    sub_color: str | None = typer.Option(None, "--sub-color", help="Subtitle colour: #RRGGBB or a name"),
    sub_outline: float | None = typer.Option(None, "--sub-outline", help="Outline thickness (default 1.6)"),
    sub_margin: int | None = typer.Option(None, "--sub-margin", help="Bottom margin in px (default 24)"),
    ar_normalize: bool = typer.Option(False, "--ar-normalize", help="Normalize Arabic (drop tashkeel/tatweel, unify alef)"),
    ar_digits: bool = typer.Option(False, "--ar-digits", help="Convert digits to Arabic-Indic ٠-٩"),
    sub_file: str | None = typer.Option(None, "--sub-file", help="External subtitle to burn: [LANG=]PATH_OR_URL"),
    translate: str | None = typer.Option(None, "--translate", help="Translate subtitles to LANG offline (argos), then burn"),
    ensure_arabic: bool | None = typer.Option(
        None, "--ensure-arabic/--no-ensure-arabic",
        help="Make sure an Arabic .srt exists: translate captions offline, else Whisper "
             "(default: `tarjim config ensure_arabic`)"),
    whisper: bool = typer.Option(False, "--whisper", help="If no subtitles exist, generate them locally then burn"),
    whisper_lang: str | None = typer.Option(None, "--whisper-lang", help="Whisper language (default ar)"),
    whisper_model: str | None = typer.Option(None, "--whisper-model", help="Whisper model (default base)"),
    sponsorblock: bool = typer.Option(False, "--sponsorblock", help="Mark SponsorBlock segments"),
    sponsorblock_remove: bool = typer.Option(False, "--sponsorblock-remove", help="Remove segments"),
    clip: str | None = typer.Option(None, "--clip", help="Trim range START-END, e.g. 0:30-1:00"),
    chapters: bool = typer.Option(False, "--chapters", help="Embed chapters"),
    thumbnail: bool = typer.Option(False, "--thumbnail", help="Embed thumbnail"),
    metadata: bool = typer.Option(False, "--metadata", help="Embed metadata"),
    limit_rate: str | None = typer.Option(None, "--limit-rate", help="e.g. 2M"),
    concurrent: int = typer.Option(0, "-N", "--concurrent", help="Concurrent fragments"),
    aria2c: bool = typer.Option(False, "--aria2c", help="Use aria2c (multi-connection, faster)"),
    gallery: bool = typer.Option(False, "--gallery", help="Use gallery-dl (image galleries)"),
    recode: str | None = typer.Option(None, "--recode", help="Recode video to FMT (e.g. mp4)"),
    remux: str | None = typer.Option(None, "--remux", help="Remux container to FMT (e.g. mp4)"),
    live: bool = typer.Option(False, "--live", help="Record a live stream from start"),
    hwaccel: str | None = typer.Option(None, "--hwaccel", help="videotoolbox|nvenc|qsv|vaapi"),
    loudnorm: bool = typer.Option(False, "--loudnorm", help="EBU R128 loudness normalization"),
    preset: str | None = typer.Option(None, "--preset", help="Apply a saved preset"),
    save_preset: str | None = typer.Option(None, "--save-preset", help="Save these options as a preset"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the download command without running it"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download and process a single URL."""
    store = _store()
    orch = Orchestrator(store, out)
    raw = dict(
        name=name, format_sel=fmt, audio_only=audio, cookies=cookies, proxy=proxy,
        po_token=po_token, extractor_args=(extractor_args or None),
        subtitles=subs, sub_langs=sub_langs, embed_subs=embed_subs, auto_subs=auto_subs,
        burn=(burn or whisper or bool(sub_file) or bool(translate)), burn_lang=burn_lang,
        dual_burn=dual_burn, crf=crf, max_size=max_size, sub_file=sub_file, translate=translate,
        max_height=max_height, clean_subs=clean_subs, sub_offset=sub_offset,
        ar_normalize=ar_normalize, ar_digits=ar_digits,
        sub_style=(_sub_style(sub_font, sub_size, sub_color, sub_outline, sub_margin) or None),
        whisper=whisper, whisper_lang=whisper_lang, whisper_model=whisper_model,
        sponsorblock_mark=(True if sponsorblock else None),
        sponsorblock_remove=(True if sponsorblock_remove else None),
        clip=clip, embed_chapters=chapters, thumbnail=thumbnail, metadata=metadata,
        limit_rate=limit_rate, concurrent_fragments=(concurrent or None), aria2c=aria2c,
        engine=("gallery-dl" if gallery else None), recode_video=recode, remux_video=remux,
        live=live, hwaccel=hwaccel, loudnorm=loudnorm,
    )
    opts = {k: v for k, v in raw.items() if v}
    if ensure_arabic is not None:  # keep an explicit off (unset -> the config default applies)
        opts["ensure_arabic"] = ensure_arabic
    if preset:
        from .core.presets import resolve as _resolve_preset
        base = _resolve_preset(preset, store)
        if base is None:
            typer.secho(f"✗ unknown preset '{preset}'", fg="red", err=True)
            raise typer.Exit(2)
        opts = {**base, **opts}   # explicit flags win
    if save_preset:
        store.save_preset(save_preset, opts)
        if not json_out:
            typer.secho(f"✓ saved preset '{save_preset}'", fg="green")
    if dry_run:
        eng = orch.select_engine(url, opts)
        cmd = eng._build(url, orch.out_dir, opts)[1] if hasattr(eng, "_build") else f"{eng.name} {url}"
        typer.echo(cmd)
        raise typer.Exit()
    try:
        job = orch.add(url, **opts)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"✗ {e}", fg="red", err=True)
        raise typer.Exit(2) from e

    def prog(ev: ProgressEvent):
        if not json_out and ev.percent is not None:
            typer.echo(f"\r  {ev.percent:5.1f}%  {ev.speed}  ETA {ev.eta}    ", nl=False)

    orch.run(job, opts, on_progress=prog)
    job = store.get(job.id)
    if json_out:
        typer.echo(json.dumps(job.to_dict(), ensure_ascii=False))
    else:
        typer.echo()
        if job.state.value == "completed":
            typer.secho(f"✓ {job.id[:8]}  {', '.join(job.files) or '(done)'}", fg="green")
            if job.error:  # post-processing warning (burn / Arabic subtitles)
                typer.secho(f"! {job.error}", fg="yellow", err=True)
        else:
            typer.secho(f"✗ {job.state.value}: {job.error}", fg="red", err=True)
            raise typer.Exit(1)


@app.command("list")
def list_jobs(
    search: str = typer.Option("", "-s", "--search", help="Filter by substring in the URL or a file path"),
    state: str = typer.Option("", "--state", help="Filter by state, e.g. completed, failed, downloading"),
    json_out: bool = typer.Option(False, "--json"),
):
    """List jobs (most recent first), optionally filtered by state and/or text."""
    if state and state not in {s.value for s in JobState}:
        typer.secho(f"✗ unknown state '{state}' "
                    f"(one of: {', '.join(s.value for s in JobState)})", fg="red", err=True)
        raise typer.Exit(2)
    jobs = _store().list(states=[state] if state else None)
    if search:
        q = search.lower()
        jobs = [j for j in jobs if q in j.url.lower() or any(q in f.lower() for f in j.files)]
    if json_out:
        typer.echo(json.dumps([j.to_dict() for j in jobs], ensure_ascii=False))
        return
    if not jobs:
        typer.echo("(no jobs)")
        return
    for j in jobs:
        typer.echo(f"{j.id[:8]}  {j.state.value:<13} {int(j.progress):3d}%  {j.url[:60]}")


@app.command("rm")
def rm(
    job_id: str = typer.Argument(..., help="Job id (or prefix)"),
    files: bool = typer.Option(False, "--files", help="Also delete downloaded files (to Trash, inside the job's folder)"),
    permanent: bool = typer.Option(False, "--permanent", help="With --files: delete permanently instead of to Trash"),
):
    """Remove a job from history, optionally deleting its files (to Trash by default)."""
    store = _store()
    all_jobs = store.list()
    match = [j for j in all_jobs if j.id == job_id or j.id.startswith(job_id)]
    if not match:
        typer.secho("no such job", fg="red", err=True)
        raise typer.Exit(1)
    orch = Orchestrator(store)
    for j in match:
        orch.delete(j.id, with_files=files, permanent=permanent)
    how = (" + files (permanent)" if permanent else " + files (Trash)") if files else ""
    typer.secho(f"removed {len(match)} job(s){how}", fg="yellow")


@app.command()
def resume(json_out: bool = typer.Option(False, "--json")):
    """Resume jobs left pending by an interrupted run."""
    store = _store()
    orch = Orchestrator(store)
    done = orch.resume_all({})
    if json_out:
        typer.echo(json.dumps([j.to_dict() for j in done], ensure_ascii=False))
    else:
        typer.echo(f"resumed {len(done)} job(s)")


_SETTINGS = {"ensure_arabic": ("on", "off")}   # key -> allowed values; unset means off


@app.command()
def config(
    key: str = typer.Argument(..., help="Setting name: ensure_arabic"),
    value: str | None = typer.Argument(None, help="New value (on|off); omit to show it"),
):
    """Show or change a default, e.g. `tarjim config ensure_arabic on`."""
    if key not in _SETTINGS:
        typer.secho(f"✗ unknown setting '{key}' (known: {', '.join(_SETTINGS)})", fg="red", err=True)
        raise typer.Exit(2)
    store = _store()
    if value is None:
        typer.echo(store.get_setting(key) or "off")
        return
    if value not in _SETTINGS[key]:
        typer.secho(f"✗ {key} must be one of: {'|'.join(_SETTINGS[key])}", fg="red", err=True)
        raise typer.Exit(2)
    store.set_setting(key, value)
    typer.secho(f"✓ {key} = {value}", fg="green")


@app.command()
def doctor():
    """Check the environment (engines present)."""
    ok = True
    for tool in ("yt-dlp", "ffmpeg"):
        present = shutil.which(tool) is not None
        ok = ok and present
        mark = typer.style("✓", fg="green") if present else typer.style("✗", fg="red")
        typer.echo(f"  {mark} {tool}")
    for tool in ("aria2c", "gallery-dl"):  # optional engines; absence is not a failure
        present = shutil.which(tool) is not None
        mark = typer.style("✓", fg="green") if present else typer.style("–", fg="yellow")
        typer.echo(f"  {mark} {tool} (optional)")

    # Subtitle burning needs libass + an Arabic-capable font (warn, don't fail).
    if shutil.which("ffmpeg"):
        from .core import burn as _burn
        libass = _burn.has_libass()
        mark = typer.style("✓", fg="green") if libass else typer.style("–", fg="yellow")
        typer.echo(f"  {mark} ffmpeg libass (subtitle burning)")
        fonts = _burn.arabic_fonts_installed()
        bundled = _burn.BUNDLED_FONTS_DIR.is_dir()
        shown = [*(f for f in fonts if f != _burn.BUNDLED_FONT)]
        if bundled:
            shown.insert(0, f"{_burn.BUNDLED_FONT} (bundled)")
        mark = typer.style("✓", fg="green") if shown else typer.style("–", fg="yellow")
        label = ", ".join(shown[:4]) if shown else "none found — burned Arabic may show □□□"
        typer.echo(f"  {mark} Arabic fonts: {label}")
    typer.echo(f"\n  tarjim {__version__}")
    raise typer.Exit(0 if ok else 1)


@app.command()
def web(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(0, "--port", help="0 = pick a free port"),
    out: str = typer.Option(".", "-o", "--out"),
    no_open: bool = typer.Option(False, "--no-open"),
    allow_lan: bool = typer.Option(False, "--allow-lan"),
    password: str | None = typer.Option(None, "--password"),
    jobs: int = typer.Option(3, "-j", "--jobs", help="Max downloads running at once (rest queue)"),
):
    """Launch the local Web UI (127.0.0.1 only by default)."""
    import secrets as _secrets
    import socket
    import threading
    import webbrowser

    import uvicorn

    from .api.server import _is_local, create_app

    if not _is_local(host) and not allow_lan:
        typer.secho("Refusing non-local bind. Use --allow-lan with --password.", fg="red", err=True)
        raise typer.Exit(2)
    if allow_lan and not password:
        typer.secho("--allow-lan requires --password.", fg="red", err=True)
        raise typer.Exit(2)
    if not port:
        s = socket.socket()
        s.bind((host, 0))
        port = s.getsockname()[1]
        s.close()
    _store().set_setting("max_concurrent", str(max(1, jobs)))
    token = _secrets.token_urlsafe(24)
    application = create_app(out_dir=out, token=token, port=port)
    url = f"http://{host}:{port}/?token={token}"
    typer.secho(f"Tarjim web → {url}", fg="green")
    typer.echo("  (token required · strict CSP · Ctrl+C to stop)")
    if not no_open and _is_local(host):
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    uvicorn.run(application, host=host, port=port, log_level="warning")


@app.command()
def batch(
    file: str = typer.Argument(..., help="A text file of URLs, one per line (# comments ok)"),
    out: str = typer.Option(".", "-o", "--out"),
    jobs: int = typer.Option(3, "-j", "--jobs", help="Concurrent downloads"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download every URL listed in a file, up to `--jobs` at a time."""
    from .core.batch import download_many
    urls = [ln.strip() for ln in Path(file).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    results = download_many(default_db_path(), out, urls, max_workers=jobs)
    if json_out:
        typer.echo(json.dumps(results, ensure_ascii=False))
    else:
        done = sum(1 for r in results if r.get("state") == "completed")
        typer.secho(f"batch: {done}/{len(urls)} completed", fg="green" if done == len(urls) else "yellow")


@app.command()
def playlist(
    url: str = typer.Argument(..., help="Playlist or channel URL"),
    out: str = typer.Option(".", "-o", "--out"),
    jobs: int = typer.Option(3, "-j", "--jobs", help="Concurrent downloads"),
    limit: int = typer.Option(0, "--limit", help="Only the first N items (0 = all)"),
    reverse: bool = typer.Option(False, "--reverse", help="Oldest first"),
    burn: bool = typer.Option(False, "--burn", help="Burn subtitles into each video"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download every video in a playlist/channel, up to `--jobs` at a time."""
    from .core.batch import download_many
    from .core.subscriptions import ytdlp_list_entries
    urls = [u for _, u in ytdlp_list_entries(url)]
    if not urls:
        typer.secho("✗ no entries (not a playlist, or yt-dlp missing)", fg="red", err=True)
        raise typer.Exit(2)
    if reverse:
        urls.reverse()
    if limit > 0:
        urls = urls[:limit]
    opts = {"burn": True} if burn else {}
    results = download_many(default_db_path(), out, urls, opts=opts, max_workers=jobs)
    if json_out:
        typer.echo(json.dumps(results, ensure_ascii=False))
    else:
        done = sum(1 for r in results if r.get("state") == "completed")
        typer.secho(f"playlist: {done}/{len(urls)} completed",
                    fg="green" if done == len(urls) else "yellow")


@app.command()
def formats(
    url: str = typer.Argument(..., help="Video URL to probe"),
    json_out: bool = typer.Option(False, "--json"),
):
    """List the video qualities (heights) a URL actually offers."""
    from .core.subscriptions import ytdlp_formats
    heights = ytdlp_formats(url)
    if json_out:
        typer.echo(json.dumps({"heights": heights}))
        return
    if not heights:
        typer.secho("✗ no formats (unsupported URL, or yt-dlp missing)", fg="red", err=True)
        raise typer.Exit(2)
    for h in heights:
        typer.echo(f"{h}p" + (" (4K)" if h >= 2160 else ""))


def _course_opts(base: dict, lec: dict) -> dict:
    """Merge manifest + per-lecture options and turn a subs map into --sub-file specs."""
    opts = {**base, **(lec.get("options") or {})}
    subs = lec.get("subs") or lec.get("subtitles") or {}
    sf = [f"{k}={v}" for k, v in subs.items()] if isinstance(subs, dict) else list(subs)
    if sf:
        opts["sub_file"] = sf
    opts["burn"] = bool(opts.get("burn") or sf or opts.get("whisper") or opts.get("translate"))
    return opts


@app.command()
def course(
    file: str = typer.Argument(..., help="JSON manifest: lectures with a video URL and per-language subtitle URLs"),
    out: str = typer.Option(".", "-o", "--out"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download a course from a JSON manifest (video + external subtitles per lecture)."""
    data = json.loads(Path(file).read_text(encoding="utf-8"))
    manifest = {"lectures": data} if isinstance(data, list) else data
    lectures = manifest.get("lectures") or manifest.get("items") or []
    if not lectures:
        typer.secho("✗ no lectures in manifest (expected a 'lectures' array)", fg="red", err=True)
        raise typer.Exit(2)
    outdir = out if out != "." else manifest.get("outdir", out)
    base = manifest.get("options") or {}
    store = _store()
    orch = Orchestrator(store, outdir)
    results = []
    for lec in lectures:
        if isinstance(lec, str):
            lec = {"video": lec}
        url = lec.get("video") or lec.get("url")
        if not url:
            results.append({"error": "lecture has no video URL"})
            continue
        opts = _course_opts(base, lec)
        try:
            job = orch.run(orch.add(url, **opts), opts)
            got = store.get(job.id)
            results.append(got.to_dict() if got else {"url": url, "error": "lost"})
        except Exception as e:  # noqa: BLE001 (unsafe URL / engine error)
            results.append({"url": url, "error": str(e)})
    if json_out:
        typer.echo(json.dumps(results, ensure_ascii=False))
    else:
        done = sum(1 for r in results if r.get("state") == "completed")
        typer.secho(f"course: {done}/{len(results)} completed",
                    fg="green" if done == len(results) else "yellow")


_CLIPBOARD = (["pbpaste"], ["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"],
              ["powershell", "-NoProfile", "-Command", "Get-Clipboard"])
_URL_RE = re.compile(r"https?://[^\s'\"<>]+")


def _clipboard_read() -> str | None:
    for cmd in _CLIPBOARD:
        if shutil.which(cmd[0]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                if r.returncode == 0:
                    return r.stdout
            except (OSError, subprocess.SubprocessError):
                continue
    return None


@app.command()
def watch(
    out: str = typer.Option(".", "-o", "--out"),
    burn: bool = typer.Option(False, "--burn", help="Burn subtitles into each video"),
):
    """Watch the clipboard and download any video URL you copy (Ctrl+C to stop)."""
    import time
    if _clipboard_read() is None:
        typer.secho("✗ no clipboard tool (Linux: install xclip or wl-clipboard)", fg="red", err=True)
        raise typer.Exit(2)
    typer.echo("Watching clipboard — copy a video URL to download it. Ctrl+C to stop.")
    orch = Orchestrator(_store(), out)
    seen: set[str] = set()
    try:
        while True:
            m = _URL_RE.search(_clipboard_read() or "")
            if m and m.group(0) not in seen:
                url = m.group(0)
                seen.add(url)
                typer.secho(f"→ {url}", fg="magenta")
                try:
                    orch.run(orch.add(url, burn=burn), {"burn": burn})
                    typer.secho("  ✓ done — waiting for the next URL…", fg="green")
                except Exception as e:  # noqa: BLE001 (keep watching after a failed URL)
                    typer.secho(f"  ✗ {e}", fg="red", err=True)
            time.sleep(1.0)
    except KeyboardInterrupt:
        typer.echo("\nstopped")


@app.command()
def schedule(
    file: str = typer.Argument(..., help="A text file of URLs, one per line (# comments ok)"),
    window: str = typer.Option(..., "--window", help="Off-peak window START-END, e.g. 00:00-07:00"),
    out: str = typer.Option(".", "-o", "--out"),
    jobs: int = typer.Option(3, "-j", "--jobs", help="Concurrent downloads"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Wait until a time window, then download a batch (e.g. nightly)."""
    import time as _time
    from datetime import datetime

    from .core.batch import download_many
    from .core.schedule import parse_hhmm, seconds_until_start, within_window
    try:
        start_s, end_s = window.split("-")
        start, end = parse_hhmm(start_s), parse_hhmm(end_s)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"✗ bad --window (use START-END, e.g. 00:00-07:00): {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    now = datetime.now()
    if not within_window(now.time(), start, end):
        wait = seconds_until_start(now, start)
        typer.secho(f"waiting {wait // 3600}h{(wait % 3600) // 60:02d}m until {start_s}…", fg="yellow")
        _time.sleep(wait)
    urls = [ln.strip() for ln in Path(file).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    results = download_many(default_db_path(), out, urls, max_workers=jobs)
    done = sum(1 for r in results if r.get("state") == "completed")
    if json_out:
        typer.echo(json.dumps(results, ensure_ascii=False))
    else:
        typer.secho(f"scheduled batch: {done}/{len(urls)} completed",
                    fg="green" if done == len(urls) else "yellow")


@app.command()
def transcribe(
    file: str = typer.Argument(..., help="Local media file to transcribe"),
    out: str | None = typer.Option(None, "-o", "--out", help="Output dir (default: the file's folder)"),
    model: str = typer.Option("base", "--model", help="Whisper model (base, small, medium, large)"),
    lang: str | None = typer.Option(None, "--lang", help="Language, e.g. ar (auto if unset)"),
    diarize: bool = typer.Option(False, "--diarize", help="Label speakers (needs whisperx + HF token)"),
    binary: str = typer.Option("whisperx", "--binary", help="Transcription tool on PATH"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Generate subtitles for a local media file with Whisper (optional speaker labels)."""
    from .core.transcribe import run_transcribe
    try:
        res = run_transcribe(file, out, binary=binary, model=model, lang=lang, diarize=diarize)
    except Exception as e:  # noqa: BLE001 (missing tool / file)
        typer.secho(f"✗ {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    if json_out:
        typer.echo(json.dumps(res, ensure_ascii=False))
    elif res["ok"]:
        typer.secho(f"✓ {', '.join(res['subtitles']) or 'done'}", fg="green")
    else:
        typer.secho("✗ transcription failed", fg="red", err=True)
        raise typer.Exit(1)


@app.command()
def bilingual(
    primary: str = typer.Argument(..., help="Primary .srt (its timing is kept)"),
    secondary: str = typer.Argument(..., help="Secondary .srt (stacked beneath each primary cue)"),
    out: str = typer.Option(..., "-o", "--out", help="Output .srt path"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Merge two subtitle files into one bilingual .srt (primary timing wins)."""
    from .core.subs import merge_files
    try:
        path = merge_files(primary, secondary, out)
    except (OSError, ValueError) as e:
        typer.secho(f"✗ {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    if json_out:
        typer.echo(json.dumps({"ok": True, "out": path}, ensure_ascii=False))
    else:
        typer.secho(f"✓ {path}", fg="green")


subs_app = typer.Typer(help="Channel/playlist/RSS subscriptions (auto-download new items).")
app.add_typer(subs_app, name="subs")


@subs_app.command("add")
def subs_add(url: str, title: str = typer.Option("", "--title")):
    """Subscribe to a channel/playlist/RSS URL."""
    try:
        s = SubscriptionManager(_store()).add(url, title)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"✗ {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    typer.secho(f"✓ subscribed {s.id[:8]}  {url}", fg="green")


@subs_app.command("list")
def subs_list(json_out: bool = typer.Option(False, "--json")):
    """List subscriptions."""
    subs = SubscriptionManager(_store()).list()
    if json_out:
        typer.echo(json.dumps([s.to_dict() for s in subs], ensure_ascii=False))
        return
    if not subs:
        typer.echo("(no subscriptions)")
        return
    for s in subs:
        typer.echo(f"{s.id[:8]}  {s.title or s.url}")


@subs_app.command("rm")
def subs_rm(sub_id: str):
    """Remove a subscription."""
    ok = SubscriptionManager(_store()).remove(sub_id)
    typer.secho("removed" if ok else "no such subscription",
                fg="yellow" if ok else "red", err=not ok)


@subs_app.command("check")
def subs_check(
    download: bool = typer.Option(False, "--download", help="Queue new items for download"),
    out: str = typer.Option(".", "-o", "--out"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Check all subscriptions for new items."""
    store = _store()
    mgr = SubscriptionManager(store, Orchestrator(store, out))
    res = mgr.check_all(download=download)
    total = sum(len(v) for v in res.values())
    if json_out:
        typer.echo(json.dumps(res, ensure_ascii=False))
    else:
        typer.echo(f"{total} new item(s){' downloaded' if download else ''}")


@app.command()
def tui(
    out: str = typer.Option(".", "-o", "--out"),
    lang: str = typer.Option("en", "--lang", help="UI language (en, ar, …)"),
):
    """Launch the terminal UI (Textual)."""
    from .tui.app import run as run_tui
    run_tui(out_dir=out, locale=lang)


presets_app = typer.Typer(help="Saved download presets.")
app.add_typer(presets_app, name="presets")


@presets_app.command("list")
def presets_list(json_out: bool = typer.Option(False, "--json")):
    """List presets (built-in and saved)."""
    from .core.presets import BUILTIN
    saved = dict(_store().list_presets())
    if json_out:
        typer.echo(json.dumps({"builtin": BUILTIN, "saved": saved}, ensure_ascii=False))
        return
    typer.secho("built-in:", bold=True)
    for name, o in BUILTIN.items():
        typer.echo(f"  {name}: {', '.join(f'{k}={v}' for k, v in o.items())}")
    typer.secho("saved:", bold=True)
    for name, o in (saved.items() or []):
        typer.echo(f"  {name}: {', '.join(f'{k}={v}' for k, v in o.items())}")
    if not saved:
        typer.echo("  (none)")


@presets_app.command("rm")
def presets_rm(name: str):
    """Remove a preset."""
    ok = _store().remove_preset(name)
    typer.secho("removed" if ok else "no such preset", fg="yellow" if ok else "red", err=not ok)


@app.callback(invoke_without_command=True)
def _main(version: bool = typer.Option(False, "--version")):
    if version:
        typer.echo(f"tarjim {__version__}")
        raise typer.Exit()


def main() -> None:
    """Console-script entry point (`tarjim`)."""
    app()


if __name__ == "__main__":
    app()
