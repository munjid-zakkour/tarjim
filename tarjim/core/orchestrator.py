"""Orchestrator — ties a Job to an engine and the store, driving the state
machine and persisting every transition (so runs are resumable)."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

from ..engines import GalleryDlEngine, HttpEngine, TorrentEngine, YtDlpEngine
from ..engines.base import EngineResult, ProgressEvent
from ..security import OutsideRoot, guard_url, resolve_within_root
from .burn import is_burned
from .job import RUN_ID, Job, JobState, owner_alive
from .subtitle_steps import (
    SubtitleSteps,
    clip_sidecars,
    drop_sidecars,
    find_video,
    needs_self_mux,
    western_sidecars,
)

if TYPE_CHECKING:   # store imports core.job, so a runtime import here would be circular
    from ..store import Store

_DIRECT_EXT = {".mp4", ".mkv", ".webm", ".m4a", ".mp3", ".opus", ".flac", ".wav", ".bin", ".ts"}


def _is_torrent(url: str) -> bool:
    return url.startswith("magnet:") or url.split("?", 1)[0].lower().endswith(".torrent")


# Options that change how a video is fetched or named, not what comes out of it.
_SAME_RESULT = {"archive", "overwrite", "burned_only", "engine", "cookies", "proxy", "po_token",
                "extractor_args", "limit_rate", "concurrent_fragments", "aria2c", "hwaccel",
                "name", "name_prefix"}


def options_key(opts: dict) -> str:
    """Same key = the same request for a video, so a finished one can be skipped."""
    kept = {k: v for k, v in opts.items() if k not in _SAME_RESULT and not k.startswith("_")
            and (v or k == "auto_subs")}
    return hashlib.sha256(json.dumps(kept, sort_keys=True, default=str).encode()).hexdigest()[:16]


TRUTHY = {"on", "1", "true", "yes"}


# job.error of a job skipped because it is in the download archive (the page translates it)
SKIPPED = "already-downloaded"

class Orchestrator:
    def __init__(self, store: Store, out_dir: str = ".",
                 ytdlp: YtDlpEngine | None = None, http: HttpEngine | None = None,
                 gallery: GalleryDlEngine | None = None, torrent: TorrentEngine | None = None,
                 thumbs_dir: str | None = None):
        self.store = store
        self.out_dir = str(Path(out_dir).expanduser())
        self.ytdlp = ytdlp or YtDlpEngine()
        self.http = http or HttpEngine()
        self.gallery = gallery or GalleryDlEngine()
        self.torrent = torrent or TorrentEngine()
        self.thumbs_dir = thumbs_dir   # where the UI's copy of each job's thumbnail goes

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
                  format_sel=opts.get("format_sel", ""), pid=os.getpid())
        return self.store.save(job)

    def run(self, job: Job, opts: dict, on_progress=None, cancel=None) -> Job:
        if "ensure_arabic" not in opts:  # explicit per-run choice wins over `tarjim config`
            opts = {**opts, "ensure_arabic": (self.store.get_setting("ensure_arabic") or "") in TRUTHY}
        # kept for resume/retry; secrets (proxy credentials, tokens) are never stored
        job.opts = {k: v for k, v in opts.items()
                    if not k.startswith("_") and k not in ("proxy", "po_token", "ensure_arabic", "burned_only")}
        job.pid, job.run = os.getpid(), RUN_ID
        if needs_self_mux(opts):
            opts = {**opts, "_self_mux": True}
        if self.thumbs_dir:
            opts = {**opts, "_thumb": str(Path(self.thumbs_dir) / job.id)}
        engine = self.select_engine(job.url, opts)
        job.engine = engine.name
        try:
            job.transition(JobState.PROBING)
            self.store.update(job)
            job.transition(JobState.READY)
            self.store.update(job)
            job.transition(JobState.DOWNLOADING)
            self.store.update(job)
        except Exception as e:  # noqa: BLE001 (illegal start state, e.g. terminal)
            job.error = str(e)
            self.store.update(job)
            return job

        def _prog(ev: ProgressEvent):
            if ev.title:
                job.title = ev.title
            if ev.percent is not None:
                job.progress = ev.percent
                job.speed, job.eta = ev.speed, ev.eta
            if on_progress:
                on_progress(ev)

        def _stage(label: str = "", pct: float = 0.0, eta: str = ""):
            """Post-processing status for the UI: what runs now, and % / ETA when known."""
            job.progress, job.speed, job.eta = pct, label, eta
            if on_progress:
                on_progress(ProgressEvent(percent=pct, speed=label, eta=eta, stage="postprocessing"))

        try:
            return self._finish(job, engine, opts, _prog, SubtitleSteps(_stage, cancel))
        except Exception as e:  # noqa: BLE001 (an unexpected error must not leave the job running)
            job.error = f"internal error: {e}"[:500]
            if job.state in (JobState.DOWNLOADING, JobState.POSTPROCESSING):
                job.transition(JobState.FAILED)
            self.store.update(job)
            return job

    def _finish(self, job: Job, engine, opts: dict, _prog, steps: SubtitleSteps) -> Job:
        """Download, then post-process (subtitles, burn) and set the final state."""
        cancel, _stage = steps.cancel, steps.stage
        stopped = lambda: cancel is not None and cancel.is_set()   # noqa: E731
        started = time.time()
        res, new_ids = self._fetch_new(job, engine, opts, _prog, cancel)
        job.engine_cmd_redacted = res.cmd_redacted
        if res.ok and res.skipped:      # downloaded before (archive): nothing to post-process
            job.error = SKIPPED
            job.files = self._skipped_files(opts, res.skipped_id)
            if any(is_burned(f) for f in job.files):
                job.opts["burned_only"] = True
            job.transition(JobState.POSTPROCESSING)
            job.transition(JobState.COMPLETED)
            self.store.update(job)
            return job
        if res.ok:
            job.files = res.files
            job.transition(JobState.POSTPROCESSING)
            _stage()                     # drop the download's 100% / speed / ETA
            self.store.update(job)
            western_sidecars(res.files)
            if opts.get("clip"):
                clip_sidecars(res.files, opts["clip"], since=started)
            if opts.get("sub_file") and not stopped() and (video := find_video(res.files)):
                scratch = tempfile.mkdtemp(prefix="tarjim_ext_")
                try:   # external tracks first: generation must see (and translate) them
                    ext = steps.externals(video, opts, scratch)
                finally:
                    shutil.rmtree(scratch, ignore_errors=True)
                opts = {**opts, "_externals": {lang: str(p) for lang, p in ext.items()}}
                job.files = job.files + [str(p) for p in ext.values() if str(p) not in job.files]
            if ((opts.get("ensure_arabic") or opts.get("gen_langs")) and not opts.get("audio_only")
                    and not stopped()):
                try:
                    added, warning = steps.generate(res.files, opts)
                    job.files = job.files + added
                    if warning:
                        job.error = warning
                except Exception as e:  # noqa: BLE001 (best-effort: never fail the download)
                    job.error = f"no subtitles generated: {e}"
            subs_ok = True     # sidecars are only removed once they are in the video
            if (opts.get("burn") or opts.get("_self_mux") or opts.get("auto_burn")
                    or opts.get("dual")) and not stopped():
                try:
                    burned, added, failed = steps.subtitles(res.files, opts)
                    if burned and not stopped() and not opts.get("keep_original"):
                        burned = self._keep_burned_only(job, res.files, burned)
                    job.files = job.files + added + ([burned] if burned else [])
                    if failed:
                        job.error = failed
                        subs_ok = False
                except Exception as e:  # noqa: BLE001 (best-effort post-processing)
                    job.error = f"subtitles failed: {e}"
                    subs_ok = False
            if main := find_video(job.files):   # downloaded/external tracks, for callers
                job.files += [str(p) for p in sorted(main.parent.glob(
                    glob.escape(main.stem) + ".*.srt")) if str(p) not in job.files]
            if res.error and res.error not in job.error:   # e.g. a subtitle fetch that failed
                job.error = "; ".join(filter(None, [job.error, res.error]))
            western_sidecars(job.files)   # incl. generated tracks
            # the burned copy has no subtitle tracks: keep every .srt beside it
            if (opts.get("file_langs") is not None and subs_ok and not stopped()
                    and not job.opts.get("burned_only")):
                job.files = drop_sidecars(job.files, opts["file_langs"])
            self.store.update(job)
            if subs_ok and not stopped() and job.files:   # finished: skip the same request next time
                main = find_video(job.files) or next((f for f in job.files if not f.endswith(".srt")), "")
                self.store.record_downloads(options_key(opts), new_ids, str(main))
            # canceled during post-processing: the download stays, the step is dropped
            job.transition(JobState.CANCELED if stopped() else JobState.COMPLETED)
            if stopped():
                _stage()
                job.error = ""     # warnings from the interrupted step are noise
            self.store.update(job)
        elif res.error == "canceled":
            if job.state not in (JobState.COMPLETED, JobState.CANCELED):
                job.transition(JobState.CANCELED)
            self.store.update(job)
        else:
            job.error = res.error
            job.transition(JobState.FAILED)
            self.store.update(job)
        return job

    def _fetch_new(self, job: Job, engine, opts: dict, _prog, cancel) -> tuple[EngineResult, list[str]]:
        """Download unless this very request finished before and its file is still there.
        yt-dlp records a video as soon as it is fetched (before any burn) and under its id
        alone, so it gets a throw-away archive and ours is written when the job finishes.
        Returns the result and the ids to record."""
        if not (opts.get("archive") or opts.get("overwrite")):
            return self._fetch(job, engine, opts, _prog, cancel), []
        done, key, skip = self.store.downloads(), options_key(opts), set()
        if opts.get("archive"):    # else "Download again": skip nothing, but record it
            skip = {item for (k, item), path in done.items() if k == key and Path(path).is_file()}
            try:   # the old archive.txt doesn't say with which options, or if the job finished
                old = Path(opts["archive"]).read_text(encoding="utf-8").splitlines()
            except OSError:
                old = []
            skip |= {ln.strip() for ln in old if ln.strip()} - {item for _k, item in done}
        with tempfile.TemporaryDirectory(prefix="tarjim_arc_") as td:
            arc = Path(td) / "archive.txt"
            arc.write_text("".join(f"{i}\n" for i in sorted(skip)), encoding="utf-8")
            res = self._fetch(job, engine, {**opts, "archive": str(arc)}, _prog, cancel,
                              taken={path for (k, _item), path in done.items() if k != key})
            got = arc.read_text(encoding="utf-8").splitlines()
        return res, [i for i in dict.fromkeys(got) if i and i not in skip]

    def _skipped_files(self, opts: dict, video_id: str) -> list[str]:
        """What the finished download of a skipped video left: its file and .srt files."""
        for (key, item), path in self.store.downloads().items():
            if video_id and key == options_key(opts) and item.split(" ", 1)[-1] == video_id:
                p = Path(path)
                if p.is_file():
                    return [path, *map(str, sorted(p.parent.glob(glob.escape(p.stem) + ".*.srt")))]
        return []

    @staticmethod
    def _fetch(job: Job, engine, opts: dict, _prog, cancel, taken=frozenset()) -> EngineResult:
        """Download. yt-dlp reuses a finished file of the same name, which is wrong for
        "Download again", for a burned copy (it would be burned a second time) and for a
        file made by a request with other options (``taken``: e.g. another quality)."""
        arc = Path(opts["archive"]) if opts.get("archive") else None    # _fetch_new's throw-away one
        before = arc.read_text(encoding="utf-8") if arc else ""
        res = engine.download(job.url, job.out_dir, opts, on_progress=_prog, cancel=cancel)
        if not (res.ok and res.reused):
            return res
        aside = []     # not deleted yet: the new download may fail or be canceled
        for p in map(Path, res.reused):
            if (burned := is_burned(p)) or opts.get("overwrite") or str(p) in taken:
                old = p.with_name(f".{p.name}.old")
                os.replace(p, old)
                aside.append((p, old, burned))
        if not aside:
            return res
        ok = False
        try:
            if arc:     # the first call has just recorded the video there
                arc.write_text(before, encoding="utf-8")
            res = engine.download(job.url, job.out_dir, opts, on_progress=_prog, cancel=cancel)
            ok = res.ok
        finally:
            for p, old, burned in aside:
                if not ok:
                    os.replace(old, p)
                elif burned:
                    os.replace(old, p.with_suffix(".burned.mp4"))   # a new burn replaces it
                else:
                    old.unlink()
        return res

    @staticmethod
    def _keep_burned_only(job: Job, files: list[str], burned: str) -> str:
        """One video per download: the burned copy takes the downloaded video's name (as
        .mp4) and the original is deleted; its .srt files stay. The job is marked so the
        editor won't re-burn (that would burn the subtitles in a second time)."""
        original = find_video(files)
        if not original:
            return burned
        target = original.with_suffix(".mp4")
        os.replace(burned, target)
        if original != target:
            original.unlink(missing_ok=True)
        job.files = [f for f in job.files if f != str(original)]
        job.opts["burned_only"] = True
        return str(target)

    def reburn(self, files: list[str], opts: dict, on_progress=None, cancel=None) -> str | None:
        """Burn subtitles into the downloaded video (Arabic shaping). Returns the
        burned file path (None if there is no video or it was canceled); raises RuntimeError
        when there is nothing to burn or the encode fails.
        ``on_progress(label, percent, eta)`` follows it (the web editor's re-burn)."""
        burned, _added, failed = SubtitleSteps(on_progress, cancel).subtitles(
            files, {**opts, "burn": True, "_self_mux": False})
        if failed:
            raise RuntimeError(failed)
        return burned

    def resume_all(self, opts: dict, on_progress=None) -> list[Job]:
        done = []
        for job in self.store.resumable():
            if job.pid != os.getpid() and owner_alive(job.pid, job.run):
                continue    # another live process (web server, Laravel queue) is running it
            # reset to a runnable start: failed→queued already allowed; others re-enter via queued
            if job.state in (JobState.PAUSED, JobState.DOWNLOADING, JobState.READY,
                             JobState.PROBING, JobState.POSTPROCESSING):
                job.state = JobState.QUEUED  # safe re-entry; engines use --continue/.part
                self.store.update(job)
            elif job.state == JobState.FAILED:
                job.transition(JobState.QUEUED)
                self.store.update(job)
            done.append(self.run(job, {**job.opts, **opts}, on_progress=on_progress))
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
