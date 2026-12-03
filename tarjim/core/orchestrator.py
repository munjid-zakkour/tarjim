"""Orchestrator — ties a Job to an engine and the store, driving the state
machine and persisting every transition (so runs are resumable)."""
from __future__ import annotations

import os
from pathlib import Path

from ..engines import GalleryDlEngine, HttpEngine, TorrentEngine, YtDlpEngine
from ..engines.base import EngineResult, ProgressEvent
from ..security import OutsideRoot, guard_url, resolve_within_root
from ..store import Store
from .job import Job, JobState

_DIRECT_EXT = {".mp4", ".mkv", ".webm", ".m4a", ".mp3", ".opus", ".flac", ".wav", ".bin", ".ts"}


def _is_torrent(url: str) -> bool:
    return url.startswith("magnet:") or url.split("?", 1)[0].lower().endswith(".torrent")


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
