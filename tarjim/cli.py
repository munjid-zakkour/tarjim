"""Tarjim CLI (Typer).

``tarjim --help`` lists the commands; ``--json`` gives machine output.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import typer
import typer.main

from . import WEB_PORT, __version__
from .core.batch import (
    course_lectures,
    download_many,
    lecture_subs,
    lecture_url,
    number_prefix,
    number_shared_names,
    read_url_list,
)
from .core.burn import make_style, pick_hwaccel
from .core.job import JobState
from .core.lang import is_lang, split_langs
from .core.orchestrator import Orchestrator
from .core.subscriptions import SubscriptionManager
from .engines.base import ProgressEvent
from .store import Store, archive_path, default_db_path, web_token_file

app = typer.Typer(add_completion=False, help="Tarjim — video + subtitles → MP4 (Arabic-first).")


def _store() -> Store:
    return Store()


_MODES = {  # vidsub's -m/--mode -> Tarjim options
    "soft": {"subtitles": True, "embed_subs": True},            # selectable track(s)
    "hard": {"burn": True},                                     # burned into the frame
    "both": {"subtitles": True, "embed_subs": True, "burn": True},
    "auto": {"subtitles": True, "embed_subs": True, "auto_burn": True},  # soft; none -> Whisper + burn
}


def _build_opts(p: dict, store: Store) -> dict:
    """Download options from `get`'s parsed parameters (shared by playlist/batch/...)."""
    mode = (p.get("mode") or "").lower()
    if mode and mode not in _MODES:
        raise typer.BadParameter("must be soft | hard | both | auto", param_hint="--mode")
    sub_file = list(p.get("sub_file") or [])
    raw = dict(
        name=p.get("name"), format_sel=p.get("fmt"), audio_only=p.get("audio"),
        audio_format=p.get("audio_format"), cookies=p.get("cookies"), proxy=p.get("proxy"),
        po_token=p.get("po_token"), extractor_args=(p.get("extractor_args") or None),
        subtitles=p.get("subs"), sub_langs=p.get("sub_langs"), embed_subs=p.get("embed_subs"),
        auto_subs=p.get("auto_subs"),
        burn=(p.get("burn") or p.get("whisper") or bool(sub_file) or bool(p.get("translate"))
              or bool(p.get("dual_burn"))),
        burn_lang=p.get("burn_lang"), dual_burn=p.get("dual_burn"), dual=p.get("dual"),
        crf=p.get("crf"), max_size=p.get("max_size"), sub_file=sub_file,
        translate=p.get("translate"), max_height=p.get("max_height"),
        clean_subs=p.get("clean_subs"), sub_offset=p.get("sub_offset"),
        ar_normalize=p.get("ar_normalize"),
        sub_style=(make_style(font=p.get("sub_font"), size=p.get("sub_size"),
                              size_top=p.get("font_size_top"), colour=p.get("sub_color"),
                              outline_colour=p.get("outline_colour"), outline=p.get("sub_outline"),
                              shadow=p.get("shadow"), margin=p.get("sub_margin")) or None),
        whisper=p.get("whisper"), whisper_lang=p.get("whisper_lang"),
        whisper_model=p.get("whisper_model"),
        sponsorblock_mark=(True if p.get("sponsorblock") else None),
        sponsorblock_remove=(True if p.get("sponsorblock_remove") else None),
        clip=p.get("clip"), embed_chapters=p.get("chapters"), thumbnail=p.get("thumbnail"),
        metadata=p.get("metadata"), limit_rate=p.get("limit_rate"),
        concurrent_fragments=(p.get("concurrent") or None), aria2c=p.get("aria2c"),
        engine=("gallery-dl" if p.get("gallery") else "http" if p.get("direct") else None),
        recode_video=p.get("recode"), remux_video=p.get("remux"), live=p.get("live"),
        hwaccel=pick_hwaccel(p.get("hw"), p.get("crf"), p.get("hwaccel")),
        loudnorm=p.get("loudnorm"),
    )
    opts = {**_MODES.get(mode, {}), **{k: v for k, v in raw.items() if v}}
    if p.get("auto_subs") is False:   # --no-auto-subs: an explicit off beats the default
        opts["auto_subs"] = False
    if mode == "soft":   # soft means no burn, even if a subtitle source was given
        opts.pop("burn", None)
    if p.get("soft_langs"):   # per-track placement: these inside the video
        opts.update(subtitles=True, embed_subs=True, soft_langs=p["soft_langs"])
    srt = (p.get("srt_langs") or "all").strip().lower()
    if srt != "all":          # the other sidecars are removed after muxing/burning
        opts["file_langs"] = [] if srt == "none" else split_langs(srt)
    if p.get("gen_langs"):
        codes = split_langs(p["gen_langs"])
        bad = [x for x in codes if not is_lang(x)]
        if bad:
            raise typer.BadParameter(f"not a language code: {', '.join(bad)}", param_hint="--gen-langs")
        opts["gen_langs"] = ",".join(codes)
    if p.get("ensure_arabic") is not None:  # keep an explicit off (unset -> the config default)
        opts["ensure_arabic"] = p["ensure_arabic"]
    archive = p.get("archive")
    if archive is None:
        archive = (store.get_setting("archive") or _DEFAULTS["archive"]) == "on"
    if archive:
        opts["archive"] = str(archive_path())
    else:
        opts["overwrite"] = True    # download it again, even over a finished file
    preset = p.get("preset") or store.get_setting("default_preset")
    if preset:
        from .core.presets import resolve as _resolve_preset
        base = _resolve_preset(preset, store)
        if base is None:
            typer.secho(f"✗ unknown preset '{preset}' (see: tarjim presets list)", fg="red", err=True)
            raise typer.Exit(2)
        opts = {**base, **opts}   # explicit flags win
    return opts


def _notify(title: str, msg: str) -> None:
    """Desktop notification when a CLI run finishes (`tarjim config notify off` to mute)."""
    if not sys.stdout.isatty() or (_store().get_setting("notify") or "on") != "on":
        return  # only for interactive runs
    try:
        if sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f"display notification {json.dumps(msg)} "
                            f"with title {json.dumps(title)}"], capture_output=True, timeout=5)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", title, msg], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


@app.command()
def get(
    ctx: typer.Context,
    url: str = typer.Argument(..., help="Video or direct media URL"),
    name: str | None = typer.Option(None, "-n", "--name"),
    mode: str | None = typer.Option(None, "-m", "--mode",
                                    help="soft (selectable track) | hard (burned) | both | auto "
                                         "(soft; no subtitles -> Whisper + burn)"),
    fmt: str | None = typer.Option(None, "-f", "--format"),
    out: str = typer.Option(".", "-o", "--out", "--outdir", help="Output directory"),
    audio: bool = typer.Option(False, "-a", "--audio", help="Audio only"),
    audio_format: str | None = typer.Option(None, "--audio-format", help="mp3 | m4a | opus | flac"),
    cookies: str | None = typer.Option(None, "-c", "--cookies", help="Browser name for cookies"),
    proxy: str | None = typer.Option(None, "--proxy"),
    po_token: str | None = typer.Option(None, "--po-token", help="YouTube PO token (anti-bot)"),
    extractor_args: str | None = typer.Option(None, "--extractor-args", help="Raw yt-dlp --extractor-args (e.g. bgutil-pot provider)"),
    subs: bool = typer.Option(False, "--subs", help="Download subtitles"),
    sub_langs: str | None = typer.Option(None, "-l", "--langs", "--sub-langs", help="e.g. ar,en or all"),
    embed_subs: bool = typer.Option(False, "--embed-subs", help="Mux subtitles as a selectable track"),
    soft_langs: str | None = typer.Option(None, "--soft-langs",
                                          help="Only these languages go inside the video as selectable tracks, e.g. ar,en"),
    srt_langs: str | None = typer.Option(None, "--srt-langs",
                                         help="Which .srt files to keep next to the video: LANGS | all (default) | none"),
    auto_subs: bool | None = typer.Option(
        None, "--auto-subs/--no-auto-subs",
        help="Auto-generated subs when no uploaded ones (default: on, unless the languages are 'all')"),
    burn: bool = typer.Option(False, "--burn", help="Burn subtitles into the video (Arabic shaping)"),
    burn_lang: str | None = typer.Option(None, "--burn-lang", help="Language to burn (default: ar, else first)"),
    dual: str | None = typer.Option(None, "--dual", help="Merged bilingual track(s), e.g. ar+en or ar+en,ar+fr "
                                    "(soft: extra selectable tracks; hard: first pair burned)"),
    dual_burn: str | None = typer.Option(None, "--dual-burn", help="Burn two languages, e.g. ar+en (bottom+top)"),
    crf: int | None = typer.Option(None, "--crf", help="Burn quality (lower = better, default 18)"),
    max_size: float | None = typer.Option(None, "--max-size", help="Cap burned file size in MB"),
    max_height: int | None = typer.Option(None, "-q", "--max-height", help="Resolution cap, e.g. 1080 or 720"),
    clean_subs: bool = typer.Option(False, "--clean-subs", help="Drop [Music]/(Applause) and tags"),
    sub_offset: float | None = typer.Option(None, "--sub-offset", help="Shift subtitles by seconds (e.g. -1.5)"),
    sub_font: str | None = typer.Option(None, "--sub-font", "--font", help="Burned subtitle font (needs Arabic glyphs)"),
    sub_size: int | None = typer.Option(None, "--sub-size", "--font-size", help="Burned subtitle font size"),
    font_size_top: int | None = typer.Option(None, "--font-size-top", help="Top line size in a dual burn"),
    sub_color: str | None = typer.Option(None, "--sub-color", "--primary-colour", help="Text colour: #RRGGBB or a name"),
    outline_colour: str | None = typer.Option(None, "--outline-colour", help="Outline colour: #RRGGBB or a name"),
    sub_outline: float | None = typer.Option(None, "--sub-outline", "--outline", help="Outline thickness (default 1.6)"),
    shadow: float | None = typer.Option(None, "--shadow", help="Shadow depth (default 0.6)"),
    sub_margin: int | None = typer.Option(None, "--sub-margin", "--margin-v", help="Bottom margin in px (default 24)"),
    ar_normalize: bool = typer.Option(False, "--ar-normalize", help="Normalize Arabic (tashkeel/tatweel, ، ؛ ؟; hamza kept)"),
    sub_file: list[str] | None = typer.Option(None, "--sub-file", help="External subtitle [LANG=]PATH_OR_URL (repeatable)"),  # noqa: B008
    translate: str | None = typer.Option(None, "--translate", help="Translate subtitles to LANG offline (argos)"),
    ensure_arabic: bool | None = typer.Option(
        None, "--ensure-arabic/--no-ensure-arabic",
        help="Make sure an Arabic .srt exists: translate captions offline, else Whisper "
             "(default: `tarjim config ensure_arabic`)"),
    gen_langs: str | None = typer.Option(
        None, "--gen-langs",
        help="Also generate subtitles in these languages, e.g. fr,tr (Claude if "
             "ANTHROPIC_API_KEY is set, else offline Argos; Whisper when the video has none)"),
    whisper: bool = typer.Option(False, "--whisper", help="If no subtitles exist, generate them locally then burn"),
    whisper_lang: str | None = typer.Option(None, "--whisper-lang", help="Whisper language (default: auto-detect)"),
    whisper_model: str | None = typer.Option(None, "--whisper-model", help="Whisper model: .bin path or name in ~/models (default large-v3)"),
    sponsorblock: bool = typer.Option(False, "--sponsorblock", help="Mark SponsorBlock segments"),
    sponsorblock_remove: bool = typer.Option(False, "--sponsorblock-remove", help="Remove segments"),
    clip: str | None = typer.Option(None, "--clip", help="Trim range START-END, e.g. 0:30-1:00"),
    chapters: bool = typer.Option(False, "--chapters", help="Embed chapters"),
    thumbnail: bool = typer.Option(False, "--thumbnail", help="Embed thumbnail"),
    metadata: bool = typer.Option(False, "--metadata", help="Embed metadata"),
    limit_rate: str | None = typer.Option(None, "--limit-rate", help="e.g. 2M"),
    concurrent: int = typer.Option(0, "-N", "-j", "--concurrent", help="Concurrent fragments"),
    aria2c: bool = typer.Option(False, "--aria2c", help="Use aria2c (multi-connection, faster)"),
    gallery: bool = typer.Option(False, "--gallery", help="Use gallery-dl (image galleries)"),
    direct: bool = typer.Option(False, "--direct", help="Treat the URL as a direct media file (HTTP)"),
    archive: bool | None = typer.Option(None, "--archive/--no-archive",
                                        help="Skip items already downloaded (default: `tarjim config archive`)"),
    keep: bool = typer.Option(False, "--keep", hidden=True, help="(vidsub) SRTs are always kept"),
    recode: str | None = typer.Option(None, "--recode", help="Recode video to FMT (e.g. mp4)"),
    remux: str | None = typer.Option(None, "--remux", help="Remux container to FMT (e.g. mp4)"),
    live: bool = typer.Option(False, "--live", help="Record a live stream from start"),
    hw: bool = typer.Option(False, "--hw", help="Hardware encoding (auto-detects a working encoder)"),
    hwaccel: str | None = typer.Option(None, "--hwaccel", help="videotoolbox|nvenc|qsv|vaapi|auto|cpu (burns on macOS default to videotoolbox)"),
    loudnorm: bool = typer.Option(False, "--loudnorm", help="EBU R128 loudness normalization"),
    preset: str | None = typer.Option(None, "--preset", "--profile", help="Apply a saved/built-in preset"),
    save_preset: str | None = typer.Option(None, "--save-preset", help="Save these options as a preset"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the download command without running it"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download and process a single URL."""
    store = _store()
    orch = Orchestrator(store, out)
    opts = _build_opts(ctx.params, store)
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
    _notify("Tarjim", ("✓ " if job.state.value == "completed" else "✗ ") + (job.files[:1] or [url])[0])
    if job.state.value != "completed":
        raise typer.Exit(1)


# playlist/batch/course/watch/schedule accept every `get` option after their own.
_PASS = {"allow_extra_args": True, "ignore_unknown_options": True}


def _extra_opts(ctx: typer.Context) -> dict:
    """Parse the `get` options given to a multi-item command, e.g.
    `tarjim playlist URL -m both --dual ar+en -l ar,en`."""
    cmd = typer.main.get_command(app).get_command(ctx, "get")
    sub = cmd.make_context("get", ["https://example.invalid", *ctx.args], parent=ctx)
    return _build_opts(sub.params, _store())


def _summary(kind: str, results: list[dict], total: int, json_out: bool) -> None:
    done = sum(1 for r in results if r.get("state") == "completed")
    if json_out:
        typer.echo(json.dumps(results, ensure_ascii=False))
    else:
        typer.secho(f"{kind}: {done}/{total} completed", fg="green" if done == total else "yellow")
    _notify("Tarjim", f"{kind}: {done}/{total} completed")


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


_ONOFF = ("on", "off")
_SETTINGS = {  # key -> allowed values (None = free text); unset means the default shown
    "ensure_arabic": _ONOFF,   # default off
    "notify": _ONOFF,          # default on: desktop notification when a CLI run finishes
    "archive": _ONOFF,         # default on: skip items already downloaded (--no-archive)
    "default_preset": None,    # a preset applied to every download (explicit flags win)
    "ytdlp_autoupdate": _ONOFF,  # desktop app: update its own yt-dlp once a day
}
_DEFAULTS = {"ensure_arabic": "off", "notify": "on", "archive": "on", "default_preset": "",
             "ytdlp_autoupdate": "on"}


@app.command()
def config(
    key: str | None = typer.Argument(None, help=f"Setting: {', '.join(_SETTINGS)} (omit to list all)"),
    value: str | None = typer.Argument(None, help="New value (on|off, or a preset name); omit to show it"),
):
    """Show or change defaults, e.g. `tarjim config ensure_arabic on`, `tarjim config default_preset share`."""
    store = _store()
    if key is None:
        for k in _SETTINGS:
            typer.echo(f"{k} = {store.get_setting(k) or _DEFAULTS[k] or '(none)'}")
        return
    if key not in _SETTINGS:
        typer.secho(f"✗ unknown setting '{key}' (known: {', '.join(_SETTINGS)})", fg="red", err=True)
        raise typer.Exit(2)
    if value is None:
        typer.echo(store.get_setting(key) or _DEFAULTS[key] or "(none)")
        return
    allowed = _SETTINGS[key]
    if allowed and value not in allowed:
        typer.secho(f"✗ {key} must be one of: {'|'.join(allowed)}", fg="red", err=True)
        raise typer.Exit(2)
    if key == "default_preset" and value not in ("", "none"):
        from .core.presets import resolve as _resolve_preset
        if _resolve_preset(value, store) is None:
            typer.secho(f"✗ unknown preset '{value}' (see: tarjim presets list)", fg="red", err=True)
            raise typer.Exit(2)
    store.set_setting(key, "" if value == "none" else value)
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
        shown = [*(f for f in fonts if f not in _burn.BUNDLED_FONTS)]
        if bundled:
            shown[:0] = [f"{f} (bundled)" for f in _burn.BUNDLED_FONTS]
        mark = typer.style("✓", fg="green") if shown else typer.style("–", fg="yellow")
        label = ", ".join(shown[:4]) if shown else "none found — burned Arabic may show □□□"
        typer.echo(f"  {mark} Arabic fonts: {label}")
    # Subtitle generation (optional): translation engine + local speech-to-text.
    import importlib.util as _iu

    from .core import translate as _tr
    if _tr.claude_ready():
        line, good = f"Claude ({_tr.MODEL}) — Argos is the fallback", True
    elif _iu.find_spec("argostranslate"):
        line, good = "Argos (offline); set ANTHROPIC_API_KEY + pip install 'tarjim[ai]' for Claude", True
    else:
        line, good = "none — pip install 'tarjim[translate]' or 'tarjim[ai]' + ANTHROPIC_API_KEY", False
    typer.echo(f"  {typer.style('✓', fg='green') if good else typer.style('–', fg='yellow')} translation: {line}")
    from .core import transcribe as _stt
    if shutil.which("whisper-cli") or shutil.which("whisper-cpp"):
        gpu = _stt.gpu_backend()
        model = _stt.ggml_model()
        stt = (f"whisper.cpp ({'GPU: ' + gpu if gpu else 'GPU if built with CUDA/Vulkan, else CPU'})"
               + ("" if model.is_file() else f" — model missing: {model}"))
        good = model.is_file()
    elif shutil.which("whisperx"):
        stt, good = "whisperx (CPU on macOS; brew install whisper-cpp for the GPU)", True
    else:
        stt, good = "none (brew install whisper-cpp)", False
    mark = typer.style("✓", fg="green") if good else typer.style("–", fg="yellow")
    typer.echo(f"  {mark} speech-to-text: {stt}")
    typer.echo(f"\n  tarjim {__version__}")
    raise typer.Exit(0 if ok else 1)



def _pick_port(host: str) -> int:
    """WEB_PORT when it's free, else any free port."""
    import socket
    for want in (WEB_PORT, 0):
        s = socket.socket()
        if os.name != "nt":   # bind like uvicorn does, so lingering connections don't read as "busy"
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, want))
            return s.getsockname()[1]
        except OSError:
            continue
        finally:
            s.close()
    raise typer.Exit(1)


@app.command()
def extension(
    out: str = typer.Option("tarjim-extension", "-o", "--out", help="Folder to put the extension in"),
    zip_out: bool = typer.Option(False, "--zip", help="Also write <folder>.zip (Firefox / store upload)"),
):
    """Install the browser extension (Chrome, Edge, Brave, Firefox): copy it to a folder and
    show how to load it. It sends the page or a link to `tarjim web` on this computer."""
    src = Path(__file__).parent / "assets" / "extension"
    dest = Path(out).expanduser().resolve()
    if dest.exists() and any(dest.iterdir()) and not (dest / "manifest.json").is_file():
        typer.secho(f"✗ {dest} exists and is not a Tarjim extension folder", fg="red", err=True)
        raise typer.Exit(2)
    shutil.copytree(src, dest, dirs_exist_ok=True)
    typer.secho(f"✓ extension → {dest}", fg="green")
    if zip_out:
        archive = shutil.make_archive(str(dest), "zip", root_dir=dest)
        typer.secho(f"✓ {archive}", fg="green")
    typer.echo(
        "\nChrome / Edge / Brave:  open chrome://extensions → Developer mode → Load unpacked → "
        f"{dest}\nFirefox:  open about:debugging#/runtime/this-firefox → Load Temporary Add-on → "
        f"{dest / 'manifest.json'}  (until Firefox restarts)\n"
        f"\nThen run `tarjim web` (port {WEB_PORT}) and use the Tarjim button or right-click → "
        "Download with Tarjim.")


@app.command()
def web(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(0, "--port", help="0 = 8765 if free (the browser extension's "
                                                "default), else any free port"),
    out: str = typer.Option(".", "-o", "--out"),
    no_open: bool = typer.Option(False, "--no-open"),
    allow_lan: bool = typer.Option(False, "--allow-lan"),
    password: str | None = typer.Option(
        None, "--password", envvar="TARJIM_WEB_PASSWORD", show_envvar=True,
        help="With --allow-lan: other devices sign in with it. Prefer the env var or the "
             "prompt: a command-line value shows in `ps`"),
    jobs: int = typer.Option(3, "-j", "--jobs", help="Max downloads running at once (rest queue)"),
):
    """Launch the local Web UI (127.0.0.1 only by default)."""
    import secrets as _secrets
    import threading
    import time
    import webbrowser

    import uvicorn

    from .api.server import _is_local, create_app

    if not _is_local(host) and not allow_lan:
        typer.secho("Refusing non-local bind. Use --allow-lan with --password.", fg="red", err=True)
        raise typer.Exit(2)
    if allow_lan and not password and sys.stdin.isatty():   # asked, not typed into argv
        password = typer.prompt("LAN password", hide_input=True, confirmation_prompt=True)
    if allow_lan and not password:
        typer.secho("--allow-lan requires a password (TARJIM_WEB_PASSWORD, the prompt, "
                    "or --password).", fg="red", err=True)
        raise typer.Exit(2)
    if not port:
        port = _pick_port(host)
        if port != WEB_PORT:
            typer.secho(f"  port {WEB_PORT} is busy — the browser extension needs its address set "
                        f"to http://127.0.0.1:{port}", fg="yellow")
    _store().set_setting("max_concurrent", str(max(1, jobs)))
    token = _secrets.token_urlsafe(24)
    application = create_app(out_dir=out, token=token, port=port,
                             password=password if allow_lan else None)
    url = f"http://{host}:{port}/?token={token}"
    typer.secho(f"Tarjim web → {url}", fg="green")
    typer.echo("  (token required · strict CSP · Ctrl+C to stop)")
    server = uvicorn.Server(uvicorn.Config(application, host=host, port=port, log_level="warning",
                                           timeout_graceful_shutdown=2))
    application.state.stopping = lambda: server.should_exit   # ends open live-update streams
    application.state.request_stop = lambda: setattr(server, "should_exit", True)  # page "Quit"
    token_file = web_token_file(port)

    def _started():
        while not server.started:      # never, if the port is taken: the process ends
            time.sleep(0.05)
        token_file.unlink(missing_ok=True)
        with os.fdopen(os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(token)
        if not no_open and _is_local(host):
            webbrowser.open(url)

    threading.Thread(target=_started, daemon=True).start()
    try:
        server.run()
    finally:
        if server.started:             # else it belongs to the server that has the port
            token_file.unlink(missing_ok=True)


@app.command(context_settings=_PASS)
def batch(
    ctx: typer.Context,
    file: str = typer.Argument(..., help="A text file of URLs, one per line (# comments ok)"),
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
    jobs: int = typer.Option(3, "-j", "--jobs", "--parallel", help="Concurrent downloads"),
    number: bool = typer.Option(False, "--number", help="Prefix files with their position (01 - …)"),
    start_number: int = typer.Option(1, "--start-number", help="First number for --number"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download every URL listed in a file, up to `--jobs` at a time (any `get` option works)."""
    urls = read_url_list(Path(file).read_text(encoding="utf-8"))
    results = download_many(default_db_path(), out, urls, opts=_extra_opts(ctx), max_workers=jobs,
                            number_start=start_number if number else None)
    _summary("batch", results, len(urls), json_out)


@app.command(context_settings=_PASS)
def playlist(
    ctx: typer.Context,
    url: str = typer.Argument(..., help="Playlist or channel URL"),
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
    jobs: int = typer.Option(3, "-j", "--jobs", "--parallel", help="Concurrent downloads"),
    limit: int = typer.Option(0, "--limit", help="Only the first N items (0 = all)"),
    reverse: bool = typer.Option(False, "--reverse", help="Oldest first"),
    number: bool = typer.Option(False, "--number", help="Prefix files with their position (01 - …)"),
    start_number: int = typer.Option(1, "--start-number", help="First number for --number"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download every video in a playlist/channel, up to `--jobs` at a time (any `get` option works)."""
    from .core.ytdlp_info import ytdlp_list_entries
    opts = _extra_opts(ctx)
    urls = [u for _, u in ytdlp_list_entries(url)]
    if not urls:
        typer.secho("✗ no entries (not a playlist, or yt-dlp missing)", fg="red", err=True)
        raise typer.Exit(2)
    if reverse:
        urls.reverse()
    if limit > 0:
        urls = urls[:limit]
    results = download_many(default_db_path(), out, urls, opts=opts, max_workers=jobs,
                            number_start=start_number if number else None)
    _summary("playlist", results, len(urls), json_out)


@app.command()
def formats(
    url: str = typer.Argument(..., help="Video URL to probe"),
    json_out: bool = typer.Option(False, "--json"),
):
    """List the video qualities (heights) a URL actually offers."""
    from .core.ytdlp_info import ytdlp_formats
    heights = ytdlp_formats(url)
    if json_out:
        typer.echo(json.dumps({"heights": heights}))
        return
    if not heights:
        typer.secho("✗ no formats (unsupported URL, or yt-dlp missing)", fg="red", err=True)
        raise typer.Exit(2)
    for h in heights:
        typer.echo(f"{h}p" + (" (4K)" if h >= 2160 else ""))


@app.command()
def captions(
    url: str = typer.Argument(..., help="Video URL to probe (nothing is downloaded)"),
    cookies: str | None = typer.Option(None, "-c", "--cookies", help="Browser name for cookies"),
    show_all: bool = typer.Option(False, "--all", help="Also list every machine-translated track"),
    json_out: bool = typer.Option(False, "--json"),
):
    """List the subtitles a video offers BEFORE downloading (uploaded, auto-generated,
    auto-translated) — then pick with `get -l ar,en [--auto-subs]`."""
    from .core.ytdlp_info import ytdlp_probe
    try:
        info = ytdlp_probe(url, cookies=cookies)
    except Exception as e:  # noqa: BLE001 (unsafe URL / yt-dlp missing)
        typer.secho(f"✗ {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    tracks = info["subtitles"]
    if json_out:
        typer.echo(json.dumps({"title": info["title"], "subtitles": tracks}, ensure_ascii=False))
        return
    if not tracks:
        typer.secho("✗ no subtitles offered (try --ensure-arabic or --whisper to generate them)",
                    fg="yellow", err=True)
        raise typer.Exit(1)
    if info["title"]:
        typer.secho(info["title"], bold=True)
    hidden = 0
    for t in tracks:
        if t["translated"] and not show_all and t["lang"] not in ("ar", "en"):
            hidden += 1
            continue
        kind = ("machine-translated" if t["translated"] else "auto-generated") if t["auto"] else "uploaded"
        typer.echo(f"  {t['lang']:<10} {kind:<19} {t['name']}")
    if hidden:
        typer.echo(f"  … {hidden} more machine-translated languages (--all)")
    typer.echo("\n  pick:  tarjim get URL -l ar,en" + ("  --auto-subs" if any(t["auto"] for t in tracks) else ""))


# Options a course manifest may set: subtitle/quality choices only. A manifest is shared
# data, so nothing that names local paths or programs (archive, cookies, proxy, engine
# args, hwaccel, recode/postprocessor args) is taken from it; pass those as flags.
_MANIFEST_OPTS = frozenset({
    "name", "subtitles", "embed_subs", "sub_langs", "auto_subs", "burn", "burn_lang", "dual",
    "dual_burn", "soft_langs", "file_langs", "gen_langs", "ensure_arabic", "clean_subs",
    "ar_normalize", "sub_offset", "sub_style", "max_height", "max_size", "crf", "whisper",
    "whisper_lang", "translate", "thumbnail", "metadata", "embed_chapters", "audio_only",
})


def _manifest_opts(raw) -> dict:
    return {k: v for k, v in raw.items() if k in _MANIFEST_OPTS} if isinstance(raw, dict) else {}


def _manifest_outdir(raw) -> str | None:
    """A manifest's `outdir`, only as a folder under the current one (never absolute/~/..)."""
    if not raw:
        return None
    p = Path(str(raw))
    if p.anchor or str(raw).startswith("~") or ".." in p.parts:   # anchor: /x, C:x, \\x on Windows
        typer.secho(f"! ignoring manifest outdir '{raw}' (use -o for a folder outside this one)",
                    fg="yellow", err=True)
        return None
    return str(p)


def _course_opts(base: dict, lec: dict) -> dict:
    """Merge manifest + per-lecture options and turn a subs map into --sub-file specs."""
    own = _manifest_opts(lec.get("options"))
    opts = {**base, **own}
    if lec.get("name") and not own.get("name"):
        opts["name"] = str(lec["name"])   # vidsub manifests name each lecture; beats a shared -n
    sf = lecture_subs(lec)
    if sf:
        opts["sub_file"] = sf
    opts["burn"] = bool(opts.get("burn") or sf or opts.get("whisper") or opts.get("translate"))
    return opts


@app.command(context_settings=_PASS)
def course(
    ctx: typer.Context,
    file: str = typer.Argument(..., help="JSON manifest: lectures with a video URL and per-language subtitle URLs"),
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
    number: bool = typer.Option(False, "--number", help="Prefix files with their position (01 - …)"),
    start_number: int = typer.Option(1, "--start-number", help="First number for --number"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Download a course from a JSON manifest (video + external subtitles per lecture)."""
    data = json.loads(Path(file).read_text(encoding="utf-8"))
    manifest = data if isinstance(data, dict) else {}
    lectures = course_lectures(data)
    if not lectures:
        typer.secho("✗ no lectures in manifest (expected a 'lectures' array)", fg="red", err=True)
        raise typer.Exit(2)
    outdir = out if out != "." else (_manifest_outdir(manifest.get("outdir")) or out)
    base = {**_extra_opts(ctx), **_manifest_opts(manifest.get("options"))}
    store = _store()
    orch = Orchestrator(store, outdir)
    results = []
    per = [_course_opts(base, lec) for lec in lectures]
    if number:
        for i, o in enumerate(per):
            o["name_prefix"] = number_prefix(i, start_number, len(lectures))
    number_shared_names(per, start_number, urls=[lecture_url(lec) for lec in lectures])
    for lec, opts in zip(lectures, per, strict=True):
        url = lecture_url(lec)
        if not url:
            results.append({"error": "lecture has no video URL"})
            continue
        try:
            job = orch.run(orch.add(url, **opts), opts)
            got = store.get(job.id)
            results.append(got.to_dict() if got else {"url": url, "error": "lost"})
        except Exception as e:  # noqa: BLE001 (unsafe URL / engine error)
            results.append({"url": url, "error": str(e)})
    _summary("course", results, len(results), json_out)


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


@app.command(context_settings=_PASS)
def watch(
    ctx: typer.Context,
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
):
    """Watch the clipboard and download any video URL you copy (Ctrl+C to stop; any `get` option works)."""
    import time
    opts = _extra_opts(ctx)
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
                    orch.run(orch.add(url, **opts), opts)
                    typer.secho("  ✓ done — waiting for the next URL…", fg="green")
                except Exception as e:  # noqa: BLE001 (keep watching after a failed URL)
                    typer.secho(f"  ✗ {e}", fg="red", err=True)
            time.sleep(1.0)
    except KeyboardInterrupt:
        typer.echo("\nstopped")


@app.command(context_settings=_PASS)
def schedule(
    ctx: typer.Context,
    file: str = typer.Argument(..., help="A text file of URLs, one per line (# comments ok)"),
    window: str = typer.Option(..., "--window", help="Off-peak window START-END, e.g. 00:00-07:00"),
    out: str = typer.Option(".", "-o", "--out"),
    jobs: int = typer.Option(3, "-j", "--jobs", "--parallel", help="Concurrent downloads"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Wait until a time window, then download a batch (e.g. nightly; any `get` option works)."""
    import time as _time
    from datetime import datetime

    from .core.schedule import parse_hhmm, seconds_until_start, within_window
    try:
        start_s, end_s = window.split("-")
        start, end = parse_hhmm(start_s), parse_hhmm(end_s)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"✗ bad --window (use START-END, e.g. 00:00-07:00): {e}", fg="red", err=True)
        raise typer.Exit(2) from e
    opts = _extra_opts(ctx)
    now = datetime.now()
    if not within_window(now.time(), start, end):
        wait = seconds_until_start(now, start)
        typer.secho(f"waiting {wait // 3600}h{(wait % 3600) // 60:02d}m until {start_s}…", fg="yellow")
        _time.sleep(wait)
    urls = read_url_list(Path(file).read_text(encoding="utf-8"))
    results = download_many(default_db_path(), out, urls, opts=opts, max_workers=jobs)
    _summary("scheduled batch", results, len(urls), json_out)


@app.command()
def transcribe(
    file: str = typer.Argument(..., help="Local media file to transcribe"),
    out: str | None = typer.Option(None, "-o", "--out", help="Output dir (default: the file's folder)"),
    model: str | None = typer.Option(
        None, "--model", help="whisper.cpp: a .bin path or name in ~/models (default large-v3); "
                              "whisperx: base/small/medium/large"),
    lang: str | None = typer.Option(None, "--lang", help="Language, e.g. ar (auto if unset)"),
    diarize: bool = typer.Option(False, "--diarize", help="Label speakers (needs whisperx + HF token)"),
    binary: str = typer.Option(
        "auto", "--binary", help="auto = whisper.cpp (GPU when available), whisperx fallback; "
                                 "or a tool name on PATH"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Generate subtitles for a local media file with Whisper (optional speaker labels)."""
    from .core.transcribe import run_transcribe, transcribe_beside
    try:
        if binary == "auto" and not diarize:
            dest = Path(out).expanduser() if out else Path(file).expanduser().resolve().parent
            dest.mkdir(parents=True, exist_ok=True)
            srt, got = transcribe_beside(file, dest, lang=lang, model=model)
            res = {"ok": True, "subtitles": [str(srt)], "lang": got}
        else:
            res = run_transcribe(file, out, binary="whisperx" if binary == "auto" else binary,
                                 model=model or "base", lang=lang, diarize=diarize)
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


@app.command(context_settings=_PASS)
def stylecard(
    ctx: typer.Context,
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
    name: str = typer.Option("stylecard", "-n", "--name", help="PNG file name (no extension)"),
    sample: str | None = typer.Option(None, "--sample", help="Arabic sample text"),
    sample_en: str | None = typer.Option(None, "--sample-en", help="English sample text (with --dual)"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Render a sample subtitle style card (no URL, no download) — try --font/--font-size/
    --primary-colour/--outline/--shadow/--margin-v/--dual ar+en before a full burn."""
    from .core import burn as burn_mod
    opts = _extra_opts(ctx)
    png = Path(out).expanduser() / f"{name}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    if not burn_mod.render_style_card(png, opts.get("sub_style"), ar_text=sample, en_text=sample_en,
                                      dual=bool(opts.get("dual") or opts.get("dual_burn"))):
        typer.secho("✗ could not render (needs ffmpeg with libass — see: tarjim doctor)", fg="red", err=True)
        raise typer.Exit(1)
    typer.echo(json.dumps({"ok": True, "file": str(png)}) if json_out else f"✓ {png}")


@app.command(context_settings=_PASS)
def preview(
    ctx: typer.Context,
    url: str = typer.Argument(..., help="Video URL"),
    out: str = typer.Option(".", "-o", "--out", "--outdir"),
    name: str = typer.Option("preview", "-n", "--name", help="PNG file name (no extension)"),
    json_out: bool = typer.Option(False, "--json"),
):
    """One real frame with the subtitle burned on it (no full download) — verify the
    style/position before a long burn. Falls back to a style card. Takes any `get` option."""
    import tempfile

    from .core import burn as burn_mod
    from .core import subs as subs_mod
    from .core.subtitle_steps import load_sub_file, parse_pairs
    from .core.ytdlp_info import ytdlp_fetch_subs, ytdlp_media_url
    opts = _extra_opts(ctx)
    png = Path(out).expanduser() / f"{name}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    style = opts.get("sub_style")
    pairs = parse_pairs(opts.get("dual_burn")) or parse_pairs(opts.get("dual"))[:1]
    kind = "card"
    with tempfile.TemporaryDirectory(prefix="tarjim_prev_") as td:
        tracks = ytdlp_fetch_subs(url, td, opts.get("sub_langs") or "ar.*,en.*", opts.get("cookies"))
        for spec in opts.get("sub_file") or []:
            loaded = load_sub_file(str(spec), td)
            if loaded:
                tracks[loaded[0]] = loaded[1]
        primary = tracks.get(pairs[0][0]) if pairs else None
        primary = primary or tracks.get(opts.get("burn_lang") or "ar") or next(iter(tracks.values()), None)
        secondary = tracks.get(pairs[0][1]) if pairs else None
        cues = subs_mod.parse_srt(subs_mod.read_sub(primary)) if primary else []
        cue = max(cues, key=lambda c: len(c.text)) if cues else None
        media = ytdlp_media_url(url, int(opts.get("max_height") or 720), opts.get("cookies")) if cue else None
        if cue and media and burn_mod.render_frame(media, (cue.start + cue.end) / 2000, png, primary,
                                                   style, secondary):
            kind = "frame"
        elif not burn_mod.render_style_card(png, style, ar_text=cue.text if cue else None,
                                            dual=bool(pairs)):
            typer.secho("✗ could not render a preview", fg="red", err=True)
            raise typer.Exit(1)
    if json_out:
        typer.echo(json.dumps({"ok": True, "kind": kind, "file": str(png)}))
    else:
        typer.secho(f"✓ {png}" + ("" if kind == "frame" else "  (no subtitles/frame — style card)"),
                    fg="green")


@app.command()
def fonts():
    """Arabic-capable fonts available for burning (and where to get more)."""
    from .core import burn as burn_mod
    installed = burn_mod.arabic_fonts_installed()
    typer.echo(f"  bundled: {', '.join(burn_mod.BUNDLED_FONTS)} (always available)")
    typer.echo("  installed: " + (", ".join(installed) if installed else "(none found)"))
    typer.echo("  more: Almarai, IBM Plex Sans Arabic, Noto Naskh Arabic, Readex Pro — "
               "https://fonts.google.com (use with --font NAME)")


def _job_mb(j) -> float:
    return sum(Path(f).stat().st_size for f in j.files if Path(f).is_file()) / 1048576


@app.command()
def history(
    last: int = typer.Option(20, "--last", help="How many recent downloads to show"),
    stats: bool = typer.Option(False, "--stats", help="Totals instead of a list"),
    json_out: bool = typer.Option(False, "--json"),
):
    """Finished downloads (newest first), or totals with --stats."""
    jobs = _store().list(states=["completed"])
    if stats:
        burned = sum(1 for j in jobs if j.opts.get("burned_only")   # the burned copy has the video's name
                     or any(f.endswith(".burned.mp4") for f in j.files))
        res = {"downloads": len(jobs), "total_mb": round(sum(_job_mb(j) for j in jobs), 1),
               "total_min": round(sum(max(j.updated_at - j.created_at, 0) for j in jobs) / 60, 1),
               "burned": burned, "failed": len(_store().list(states=["failed"]))}
        if json_out:
            typer.echo(json.dumps(res))
        else:
            typer.echo("  " + "   ".join(f"{k}: {v}" for k, v in res.items()))
        return
    rows = jobs[:max(last, 0)]
    if json_out:
        typer.echo(json.dumps([j.to_dict() for j in rows], ensure_ascii=False))
        return
    from datetime import datetime
    for j in rows:
        when = datetime.fromtimestamp(j.updated_at).strftime("%Y-%m-%d %H:%M")
        names = ", ".join(Path(f).name for f in j.files) or j.url
        typer.echo(f"{when}  {names}  ({_job_mb(j):.1f}MB)")
    if not rows:
        typer.echo("(no finished downloads yet)")


@app.command()
def profiles():
    """Built-in and saved presets (vidsub 'profiles'; use with --preset/--profile NAME)."""
    presets_list(json_out=False)


@app.command()
def selftest(
    keep: bool = typer.Option(False, "--keep", help="Keep the test files"),
    out: str | None = typer.Option(None, "-o", "--out", help="Where to put them (default: a temp dir)"),
):
    """Run the subtitle pipeline on a synthetic clip — no network, no URLs. Verifies on
    THIS machine: mux, Arabic shaping + burn, dual burn, soft tracks and subtitle tools."""
    import tempfile

    from .core import burn as burn_mod
    from .core import subs as subs_mod
    work = Path(out).expanduser() if out else Path(tempfile.mkdtemp(prefix="tarjim_selftest_"))
    work.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, bool]] = []

    def step(label: str, ok: bool):
        results.append((label, ok))
        typer.echo(f"  {typer.style('✓', fg='green') if ok else typer.style('✗', fg='red')} {label}")
        return ok

    def streams(path: Path, kind: str) -> int:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", kind, "-show_entries",
                            "stream=index", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        return len([ln for ln in r.stdout.splitlines() if ln.strip()])

    typer.secho(f"tarjim {__version__} selftest  ({work})", bold=True)
    if not step("ffmpeg + ffprobe on PATH", bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))):
        raise typer.Exit(1)
    step("ffmpeg has libass (burning)", burn_mod.has_libass())
    video = work / "clip.mp4"
    step("synthetic clip", burn_mod.call_ffmpeg(
        "-f", "lavfi", "-i", "testsrc2=s=640x360:d=3", "-f", "lavfi", "-i", "sine=d=3",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(video)) == 0)
    ar, en = work / "clip.ar.srt", work / "clip.en.srt"
    ar.write_text("1\n00:00:00,200 --> 00:00:02,500\n[موسيقى] مرحباً , كيف حالك ?\n", encoding="utf-8")
    en.write_text("1\n00:00:00,200 --> 00:00:02,500\nHello, how are you?\n", encoding="utf-8")
    probe = work / "probe.srt"
    probe.write_text(ar.read_text(encoding="utf-8"), encoding="utf-8")
    subs_mod.clean_file(probe)
    subs_mod.transform_file(probe, normalize=True)
    subs_mod.shift_file(probe, 0.5)
    txt = probe.read_text(encoding="utf-8")
    step("subtitle tools (clean · normalize ، ؟ · shift)",
         "موسيقى" not in txt and "؟" in txt and "00:00:00,700" in txt)
    merged = work / "clip.ar+en.srt"
    subs_mod.merge_files(ar, en, merged)
    step("bilingual merge", "Hello" in merged.read_text(encoding="utf-8"))
    burned = work / "clip.burned.mp4"
    step("Arabic burn (shaping=complex, bundled font)",
         burn_mod.burn_subtitles(video, ar, burned, crf=30) and streams(burned, "v") == 1)
    dual = work / "clip.dual.mp4"
    step("dual burn (ar bottom + en top)",
         burn_mod.burn_subtitles(video, ar, dual, crf=30, secondary_srt=en))
    soft = work / "soft.mp4"
    shutil.copy2(video, soft)
    step("soft tracks (ar + ar+en, selectable)",
         burn_mod.mux_subs(soft, [("ar", ar), ("ar+en", merged)]) and streams(soft, "s") == 2)
    step("style card", burn_mod.render_style_card(work / "card.png", dual=True))
    import importlib.util

    from .core import translate as tr_mod
    if getattr(sys, "frozen", False) or importlib.util.find_spec("argostranslate"):
        if not step("offline translation engine (Argos) loads", tr_mod.import_argos() is not None):
            try:   # show why: the selftest is how a broken bundle gets diagnosed
                import argostranslate.translate  # noqa: F401
            except Exception as e:  # noqa: BLE001
                typer.echo(f"    {type(e).__name__}: {e}")
    hw = burn_mod.detect_hwaccel()
    typer.echo(f"  · hardware encoder: {hw or 'none (software x264)'}")
    passed = sum(ok for _, ok in results)
    typer.secho(f"\n{passed}/{len(results)} passed", fg="green" if passed == len(results) else "red")
    if not keep and not out:
        shutil.rmtree(work, ignore_errors=True)
    raise typer.Exit(0 if passed == len(results) else 1)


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
    """Console-script entry point (`tarjim`). `tarjim URL …` is short for `tarjim get URL …`."""
    if len(sys.argv) > 1 and re.match(r"^(https?://|magnet:)", sys.argv[1]):
        sys.argv.insert(1, "get")
    app()


if __name__ == "__main__":
    app()
