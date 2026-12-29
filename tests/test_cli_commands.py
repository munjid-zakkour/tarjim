"""The commands as a user runs them: what they print, and the exit code scripts rely on."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typer.testing import CliRunner  # noqa: E402

import tarjim.cli as cli  # noqa: E402
from tarjim.core import burn, transcribe, ytdlp_info  # noqa: E402
from tarjim.core.job import Job, JobState  # noqa: E402
from tarjim.engines.base import EngineResult, ProgressEvent  # noqa: E402
from tarjim.engines.ytdlp import YtDlpEngine  # noqa: E402
from tarjim.store import Store  # noqa: E402

URL = "https://video.example/watch"
SRT = "1\n00:00:00,000 --> 00:00:02,000\n{}\n"


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Runs a command with its own database and a yt-dlp that writes a small file."""
    db = tmp_path / "data" / "t.db"
    monkeypatch.setattr(cli, "_store", lambda: Store(db))
    monkeypatch.setattr(cli, "default_db_path", lambda: db)
    monkeypatch.setattr(cli, "archive_path", lambda: tmp_path / "data" / "archive.txt")
    monkeypatch.chdir(tmp_path)
    fetched = []

    def download(self, url, out_dir, opts, on_progress=None, cancel=None):
        fetched.append(url)
        if "broken" in url:
            return EngineResult(ok=False, error="HTTP 404")
        on_progress(ProgressEvent(percent=50.0, speed="1MiB/s", eta="00:01"))
        path = os.path.join(out_dir, f"{opts.get('name_prefix') or ''}{opts.get('name') or len(fetched)}.mp4")
        os.makedirs(out_dir, exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"video")
        return EngineResult(ok=True, files=[path])

    monkeypatch.setattr(YtDlpEngine, "download", download)

    def invoke(*args, code=0):
        r = CliRunner().invoke(cli.app, [str(a) for a in args])
        assert r.exit_code == code, (r.output, r.exception)
        return r.output

    invoke.db, invoke.fetched = db, fetched
    return invoke


# ---- downloads -------------------------------------------------------------
def test_get_reports_success_failure_and_bad_urls(run):
    out = run("get", URL, "-n", "clip")
    assert "50.0%" in out and "✓" in out and "clip.mp4" in out
    assert "HTTP 404" in run("get", URL + "/broken", code=1)
    run("get", "--", "-exec", code=2)
    job = json.loads(run("get", URL + "/2", "--json"))
    assert job["state"] == "completed" and os.path.isfile(job["files"][0])
    run("get", URL, "--preset", "nope", code=2)


def test_get_dry_run_downloads_nothing_and_saves_the_preset(run):
    out = run("get", URL, "--max-height", "720", "--save-preset", "small", "--dry-run")
    assert "yt-dlp" in out and "720" in out and not run.fetched
    assert "small" in run("presets", "list") and "study" in run("profiles")
    assert json.loads(run("presets", "list", "--json"))["saved"]["small"]["max_height"] == 720
    assert "removed" in run("presets", "rm", "small") and "(none)" in run("presets", "list")


def test_batch_and_playlist(run, tmp_path, monkeypatch):
    (tmp_path / "urls.txt").write_text(f"# mine\n{URL}/1\n{URL}/broken\n")
    assert "batch: 1/2 completed" in run("batch", "urls.txt")
    monkeypatch.setattr(ytdlp_info, "ytdlp_list_entries", lambda u: [(str(i), f"{URL}/p{i}") for i in range(4)])
    run.fetched.clear()
    assert "playlist: 2/2 completed" in run("playlist", URL, "--limit", "2", "--reverse", "-j", "1")
    assert run.fetched == [f"{URL}/p3", f"{URL}/p2"]
    monkeypatch.setattr(ytdlp_info, "ytdlp_list_entries", lambda u: [])
    run("playlist", URL, code=2)


def test_course_numbers_its_lectures_and_reports_a_missing_url(run, tmp_path):
    (tmp_path / "c.json").write_text(json.dumps({"outdir": "algo", "lectures": [
        {"name": "Intro", "video": URL + "/1"}, {"name": "no link"}, {"name": "Trees", "video": URL + "/3"}]}))
    res = json.loads(run("course", "c.json", "--number", "--json"))
    assert [r.get("state") for r in res] == ["completed", None, "completed"] and "no video URL" in res[1]["error"]
    names = sorted(p.name for p in (tmp_path / "algo").iterdir())
    assert len(names) == 2 and "Intro" in names[0] and "Trees" in names[1] and names[0] < names[1]
    (tmp_path / "e.json").write_text("{}")
    run("course", "e.json", code=2)


def test_schedule_waits_for_the_window(run, tmp_path, monkeypatch):
    from tarjim.core import schedule
    (tmp_path / "urls.txt").write_text(URL + "\n")
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    monkeypatch.setattr(schedule, "within_window", lambda *a: False)
    monkeypatch.setattr(schedule, "seconds_until_start", lambda *a: 5400)
    out = run("schedule", "urls.txt", "--window", "02:00-07:00")
    assert "waiting 1h30m until 02:00" in out and 5400 in slept and "1/1 completed" in out
    run("schedule", "urls.txt", "--window", "late", code=2)


def test_watch_downloads_each_copied_link_once(run, monkeypatch):
    copied = iter(["", f"look: {URL}/a", f"look: {URL}/a", f"{URL}/b"])

    def clipboard():
        try:
            return next(copied)
        except StopIteration:
            raise KeyboardInterrupt from None

    monkeypatch.setattr(cli, "_clipboard_read", clipboard)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    assert "stopped" in run("watch")
    assert run.fetched == [f"{URL}/a", f"{URL}/b"]
    monkeypatch.setattr(cli, "_clipboard_read", lambda: None)
    run("watch", code=2)


# ---- the job list ----------------------------------------------------------
def test_list_history_and_rm(run, tmp_path):
    assert "(no jobs)" in run("list") and "(no finished downloads yet)" in run("history")
    run("get", URL, "-n", "clip")
    assert "completed" in run("list") and "clip.mp4" in run("history")
    assert "downloads: 1" in run("history", "--stats")
    assert json.loads(run("history", "--json"))[0]["url"] == URL
    run("list", "--state", "nope", code=2)
    run("rm", "zzz", code=1)
    with Store(run.db) as st:
        jid = st.list()[0].id
    assert "removed 1 job(s) + files (permanent)" in run("rm", jid[:8], "--files", "--permanent")
    assert not (tmp_path / "clip.mp4").exists() and "(no jobs)" in run("list")


def test_resume_finishes_what_was_left(run):   # e.g. the app was closed
    with Store(run.db) as st:
        st.save(Job(url=URL, state=JobState.QUEUED, out_dir="."))
    assert "resumed 1 job(s)" in run("resume")
    assert "completed" in run("list")


def test_subscriptions(run, monkeypatch):
    from tarjim.core import subscriptions
    monkeypatch.setattr(subscriptions, "ytdlp_list_entries", lambda u: [("a", URL + "/a")])
    assert "(no subscriptions)" in run("subs", "list")
    run("subs", "add", "-x", code=2)
    assert "subscribed" in run("subs", "add", "https://ch.example/feed", "--title", "Lessons")
    assert "Lessons" in run("subs", "list")
    assert "1 new item(s)" in run("subs", "check")
    assert "1 new item(s) downloaded" in run("subs", "check", "--download") and len(run.fetched) == 1
    assert "0 new item(s)" in run("subs", "check")
    sid = json.loads(run("subs", "list", "--json"))[0]["id"]
    assert "removed" in run("subs", "rm", sid)


# ---- looking before downloading --------------------------------------------
def test_formats_and_captions(run, monkeypatch):
    monkeypatch.setattr(ytdlp_info, "ytdlp_formats", lambda u: [2160, 720])
    assert "2160p (4K)" in run("formats", URL) and json.loads(run("formats", URL, "--json")) == {"heights": [2160, 720]}
    monkeypatch.setattr(ytdlp_info, "ytdlp_formats", lambda u: [])
    run("formats", URL, code=2)

    def track(lang, auto=False, translated=False):
        return {"lang": lang, "auto": auto, "translated": translated, "name": lang.upper()}
    info = {"title": "Lesson", "subtitles": [track("en"), track("ar", True, True), track("fr", True, True)]}
    monkeypatch.setattr(ytdlp_info, "ytdlp_probe", lambda u, cookies=None: info)
    out = run("captions", URL)
    assert "uploaded" in out and "1 more machine-translated" in out and "--auto-subs" in out
    assert "FR" in run("captions", URL, "--all")
    info["subtitles"] = []
    run("captions", URL, code=1)


# ---- local files -----------------------------------------------------------
def test_bilingual(run, tmp_path):
    (tmp_path / "ar.srt").write_text(SRT.format("مرحبا"), encoding="utf-8")
    (tmp_path / "en.srt").write_text(SRT.format("Hello"), encoding="utf-8")
    run("bilingual", "ar.srt", "en.srt", "-o", "both.srt")
    text = (tmp_path / "both.srt").read_text(encoding="utf-8")
    assert text.index("مرحبا") < text.index("Hello")
    run("bilingual", "ar.srt", "missing.srt", "-o", "x.srt", code=2)


def test_transcribe(run, tmp_path, monkeypatch):
    monkeypatch.setattr(transcribe, "transcribe_beside", lambda f, dest, lang=None, model=None: (dest / "v.ar.srt", "ar"))
    (tmp_path / "v.mp4").write_bytes(b"x")
    assert json.loads(run("transcribe", "v.mp4", "--json"))["lang"] == "ar"
    monkeypatch.setattr(transcribe, "run_transcribe", lambda *a, **k: {"ok": False, "subtitles": []})
    run("transcribe", "v.mp4", "--diarize", code=1)

    def missing(*a, **k):
        raise RuntimeError("whisper not found")
    monkeypatch.setattr(transcribe, "transcribe_beside", missing)
    assert "whisper not found" in run("transcribe", "v.mp4", code=2)


# ---- this computer ---------------------------------------------------------
def test_doctor_fails_only_without_the_required_tools(run, monkeypatch):
    monkeypatch.setattr(burn, "has_libass", lambda: True)
    monkeypatch.setattr(cli.shutil, "which", lambda t: t if t in ("yt-dlp", "ffmpeg") else None)
    out = run("doctor")
    assert "aria2c (optional)" in out and "Arabic fonts" in out
    monkeypatch.setattr(cli.shutil, "which", lambda t: None)
    run("doctor", code=1)
    assert "Cairo" in run("fonts")


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe") and burn.has_libass()),
                    reason="needs ffmpeg with libass")
def test_selftest_passes_on_a_working_machine(run, tmp_path):
    out = run("selftest", "-o", tmp_path / "work", "--keep")
    assert "✗" not in out and (tmp_path / "work" / "clip.burned.mp4").is_file()
