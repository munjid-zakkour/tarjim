"""Orchestrator — ties a Job to an engine and the store, driving the state
machine and persisting every transition (so runs are resumable)."""
from __future__ import annotations

import glob
import os
import re
from pathlib import Path

from ..engines import GalleryDlEngine, HttpEngine, TorrentEngine, YtDlpEngine
from ..engines.base import EngineResult, ProgressEvent
from ..security import OutsideRoot, guard_url, resolve_within_root
from ..store import Store
from .job import Job, JobState

_DIRECT_EXT = {".mp4", ".mkv", ".webm", ".m4a", ".mp3", ".opus", ".flac", ".wav", ".bin", ".ts"}
_VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".ts"}


def _is_torrent(url: str) -> bool:
    return url.startswith("magnet:") or url.split("?", 1)[0].lower().endswith(".torrent")


def _sub_lang_of(path: Path) -> str:
    """Language code from a yt-dlp subtitle filename ('name [id].ar.srt' -> 'ar')."""
    m = re.search(r"\.([a-zA-Z]{2,3})(?:-[A-Za-z0-9]+)?\.srt$", path.name)
    return m.group(1).lower() if m else "und"


def _find_video(files: list[str]) -> Path | None:
    return next((Path(f) for f in files if Path(f).suffix.lower() in _VIDEO_EXT
                 and Path(f).exists()), None)


def _sidecars(video: Path) -> dict[str, Path]:
    """The video's .srt sidecars by language (first file per language wins)."""
    by_lang: dict[str, Path] = {}
    for s in sorted(video.parent.glob(glob.escape(video.stem) + "*.srt")):
        by_lang.setdefault(_sub_lang_of(s), s)
    return by_lang


_TRUE = {"on", "1", "true", "yes"}


def _load_sub_file(spec: str, dest_dir: str) -> tuple[str, Path] | None:
    """Fetch/convert an external subtitle given as ``[LANG=]PATH_OR_URL``.

    Local files and http(s) URLs are supported; vtt/ass/ssa are converted to
    srt via ffmpeg. Returns (lang, srt_path) or None. The URL is validated by
    ``guard_url`` (scheme allowlist); it is the user's own CLI input.
    """
    import shutil

    from .burn import _ffmpeg

    lang, src = "ar", spec
    m = re.match(r"^([A-Za-z]{2,3})=(.+)$", spec)
    if m:
        lang, src = m.group(1).lower(), m.group(2)
    raw = Path(dest_dir) / f"ext.{lang}.raw"
    if re.match(r"^https?://", src):
        import urllib.request
        guard_url(src)  # scheme allowlist; reject leading '-'
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (scheme guarded)
                raw.write_bytes(resp.read())
        except OSError:
            return None
    else:
        p = Path(src).expanduser()
        if not p.is_file():
            return None
        shutil.copy2(p, raw)
    srt = Path(dest_dir) / f"ext.{lang}.srt"
    head = raw.read_bytes()[:512].lstrip()
    if b"-->" in head and b"WEBVTT" not in head:
        raw.replace(srt)  # already SRT-like
    elif _ffmpeg("-i", str(raw), str(srt)) != 0 or not srt.exists():
        return None
    return lang, srt


class Orchestrator:
    def __init__(self, store: Store, out_dir: str = ".",
                 ytdlp: YtDlpEngine | None = None, http: HttpEngine | None = None,
                 gallery: GalleryDlEngine | None = None, torrent: TorrentEngine | None = None):
        self.store = store
        self.out_dir = str(Path(out_dir).expanduser())
        self.ytdlp = ytdlp or YtDlpEngine()
        self.http = http or HttpEngine()
        self.gallery = gallery or GalleryDlEngine()
        self.torrent = torrent or TorrentEngine()

    def select_engine(self, url: str, opts: dict):
        if opts.get("engine") == "http":
            return self.http
        if opts.get("engine") == "yt-dlp":
            return self.ytdlp
        if opts.get("engine") == "gallery-dl":
            return self.gallery
        if opts.get("engine") == "torrent" or _is_torrent(url):
            return self.torrent
        path = url.split("?", 1)[0].lower()
        return self.http if os.path.splitext(path)[1] in _DIRECT_EXT else self.ytdlp

    def add(self, url: str, kind: str = "video", **opts) -> Job:
        # magnets have no http scheme; allow them when the URL is a torrent input
        guard_url(url, allow_magnet=opts.get("allow_magnet", False) or _is_torrent(url))  # fail fast
        job = Job(url=url, kind=kind, out_dir=self.out_dir,
                  engine=self.select_engine(url, opts).name,
                  format_sel=opts.get("format_sel", ""))
        return self.store.save(job)

    def run(self, job: Job, opts: dict, on_progress=None, cancel=None) -> Job:
        if "ensure_arabic" not in opts:  # explicit per-run choice wins over `tarjim config`
            opts = {**opts, "ensure_arabic": (self.store.get_setting("ensure_arabic") or "") in _TRUE}
        engine = self.select_engine(job.url, opts)
        job.engine = engine.name
        try:
            job.transition(JobState.PROBING)
            self.store.save(job)
            job.transition(JobState.READY)
            self.store.save(job)
            job.transition(JobState.DOWNLOADING)
            self.store.save(job)
        except Exception as e:  # noqa: BLE001 (illegal start state, e.g. terminal)
            job.error = str(e)
            self.store.save(job)
            return job

        def _prog(ev: ProgressEvent):
            if ev.percent is not None:
                job.progress = ev.percent
                job.speed, job.eta = ev.speed, ev.eta
            if on_progress:
                on_progress(ev)

        res: EngineResult = engine.download(job.url, job.out_dir, opts, on_progress=_prog, cancel=cancel)
        job.engine_cmd_redacted = res.cmd_redacted
        if res.ok:
            job.files = res.files
            job.transition(JobState.POSTPROCESSING)
            self.store.save(job)
            if opts.get("ensure_arabic") and not opts.get("audio_only"):
                try:
                    added, warning = self._ensure_arabic(res.files, opts)
                    job.files = job.files + added
                    if warning:
                        job.error = warning
                except Exception as e:  # noqa: BLE001 (best-effort: never fail the download)
                    job.error = f"no Arabic subtitles: {e}"
            if opts.get("burn"):
                try:
                    burned = self._burn(res.files, opts)
                    if burned:
                        job.files = job.files + [burned]
                except Exception as e:  # noqa: BLE001 (burn is best-effort post-processing)
                    job.error = f"burn failed: {e}"
            self.store.save(job)
            job.transition(JobState.COMPLETED)
            self.store.save(job)
        elif res.error == "canceled":
            if job.state not in (JobState.COMPLETED, JobState.CANCELED):
                job.transition(JobState.CANCELED)
            self.store.save(job)
        else:
            job.error = res.error
            job.transition(JobState.FAILED)
            self.store.save(job)
        return job

    def _ensure_arabic(self, files: list[str], opts: dict) -> tuple[list[str], str]:
        """Make sure an Arabic .srt sits next to the video, cheapest path first:
        Arabic already there -> nothing; other captions -> translate offline;
        none -> Whisper (auto-detect), translating unless the speech is Arabic
        (the original-language transcript is kept too). Returns (new files, warning)."""
        import shutil
        import tempfile

        from . import subs as subs_mod
        from . import transcribe

        video = _find_video(files)
        if not video:
            return [], ""
        by_lang = _sidecars(video)
        if "ar" in by_lang:
            return [], ""
        added: list[str] = []
        if by_lang:
            src_lang = "en" if "en" in by_lang else next(iter(by_lang))
            src = by_lang[src_lang]
        else:
            m = opts.get("whisper_model")  # a ggml .bin path overrides the default model
            scratch = tempfile.mkdtemp(prefix="tarjim_whisper_")
            try:
                srt, src_lang = transcribe.whisper_cpp(
                    video, scratch, model=m if m and Path(m).expanduser().is_file() else None)
                src = video.with_name(f"{video.stem}.{src_lang}.srt")
                shutil.move(str(srt), src)
            except RuntimeError as e:
                return [], f"no Arabic subtitles: {e}"
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
            added.append(str(src))
            if src_lang == "ar":
                return added, ""
        ar = video.with_name(f"{video.stem}.ar.srt")
        frm = src_lang if src_lang != "und" else "en"
        if subs_mod.translate_file(src, ar, frm, "ar"):
            return [str(ar)] + added, ""
        return added, (f"no Arabic subtitles: offline translation {frm}→ar unavailable — "
                       f"pip install 'tarjim[translate]' and install the argos {frm}→ar model")

    def _burn(self, files: list[str], opts: dict) -> str | None:
        """Burn subtitles into the downloaded video (Arabic shaping). Returns the
        burned file path, or None if there is no video or no usable subtitle."""
        import shutil
        import tempfile

        from . import burn as burn_mod
        from . import subs as subs_mod

        video = _find_video(files)
        if not video:
            return None

        scratch = tempfile.mkdtemp(prefix="tarjim_sub_")
        try:
            by_lang = _sidecars(video)
            # external subtitle(s) (--sub-file / course subs) override same-lang platform subs
            sf = opts.get("sub_file")
            for spec in (sf if isinstance(sf, list) else [sf] if sf else []):
                loaded = _load_sub_file(str(spec), scratch)
                if loaded:
                    by_lang[loaded[0]] = loaded[1]
            if not by_lang and opts.get("whisper"):
                wlang = opts.get("whisper_lang") or "ar"
                try:
                    from .transcribe import run_transcribe
                    res = run_transcribe(str(video), out_dir=str(video.parent), lang=wlang,
                                         model=opts.get("whisper_model") or "base")
                    if res.get("ok") and res.get("subtitles"):
                        by_lang[wlang] = Path(res["subtitles"][0])
                except (RuntimeError, OSError):
                    pass  # whisperx missing / failed -> just skip burning
            if not by_lang:
                return None

            # Offline translation into a missing target language (machine quality).
            tgt = (opts.get("translate") or "").lower()
            if tgt and tgt not in by_lang:
                srcl, srcp = next(iter(by_lang.items()))
                dst = Path(scratch) / f"tr.{tgt}.srt"
                if subs_mod.translate_file(srcp, dst, srcl if srcl != "und" else "en", tgt):
                    by_lang[tgt] = dst

            def pick(lang: str | None):
                if lang and lang in by_lang:
                    return by_lang[lang]
                return by_lang.get("ar") or next(iter(by_lang.values()))

            primary = pick(opts.get("burn_lang"))
            secondary = None
            dual = opts.get("dual_burn")
            if dual and "+" in str(dual):
                l1, l2 = (p.strip().lower() for p in str(dual).split("+", 1))
                primary, secondary = by_lang.get(l1) or primary, by_lang.get(l2)

            # Preprocess on COPIES so the user's downloaded .srt sidecars stay intact.
            if (opts.get("clean_subs") or opts.get("sub_offset")
                    or opts.get("ar_normalize") or opts.get("ar_digits")):
                def _prep(sp):
                    if sp is None:
                        return None
                    dst = Path(scratch) / f"prep_{Path(sp).name}"
                    shutil.copy2(sp, dst)
                    if opts.get("clean_subs"):
                        subs_mod.clean_file(dst)
                    if opts.get("sub_offset"):
                        subs_mod.shift_file(dst, float(opts["sub_offset"]))
                    if opts.get("ar_normalize") or opts.get("ar_digits"):
                        subs_mod.transform_file(dst, normalize=bool(opts.get("ar_normalize")),
                                                digits=bool(opts.get("ar_digits")))
                    return dst

                primary, secondary = _prep(primary), _prep(secondary)

            out_path = video.with_name(f"{video.stem}.burned.mp4")
            ok = burn_mod.burn_subtitles(
                video, primary, out_path,
                style=opts.get("sub_style"), crf=int(opts.get("crf") or 18),
                hwaccel=opts.get("hwaccel"),
                max_size_mb=(float(opts["max_size"]) if opts.get("max_size") else None),
                secondary_srt=secondary,
            )
            return str(out_path) if ok and out_path.exists() else None
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def resume_all(self, opts: dict, on_progress=None) -> list[Job]:
        done = []
        for job in self.store.resumable():
            # reset to a runnable start: failed→queued already allowed; others re-enter via queued
            if job.state in (JobState.PAUSED, JobState.DOWNLOADING, JobState.READY,
                             JobState.PROBING, JobState.POSTPROCESSING):
                job.state = JobState.QUEUED  # safe re-entry; engines use --continue/.part
                self.store.save(job)
            elif job.state == JobState.FAILED:
                job.transition(JobState.QUEUED)
                self.store.save(job)
            done.append(self.run(job, opts, on_progress=on_progress))
        return done

    def delete(self, job_id: str, with_files: bool = False, permanent: bool = False) -> bool:
        job = self.store.get(job_id)
        if not job:
            return False
        if with_files and job.out_dir:
            from send2trash import send2trash  # lazy: only needed when deleting files
            for f in job.files:
                try:
                    p = resolve_within_root(f, [job.out_dir])  # only inside the job's root
                    if not p.exists():
                        continue
                    p.unlink() if permanent else send2trash(str(p))  # trash = recoverable default
                except (OutsideRoot, OSError):
                    continue
        return self.store.delete(job_id)
