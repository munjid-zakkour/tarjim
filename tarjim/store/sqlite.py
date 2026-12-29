"""SQLite (WAL) persistence for jobs, settings and the download archive.

Stdlib-only. The DB lives in the OS-correct app-data directory so state and
history survive restarts (enabling `tarjim resume`).
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from collections.abc import Iterable
from pathlib import Path

from ..core.job import RESUMABLE, Job, JobState, owner_alive
from ..core.subscriptions import Subscription


def archive_path() -> Path:
    """yt-dlp --download-archive file: what was already downloaded (skipped next time)."""
    return app_data_dir() / "archive.txt"


def app_data_dir(app: str = "tarjim") -> Path:
    """OS-correct per-user data directory (no external deps)."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / app


def default_db_path() -> Path:
    return app_data_dir() / "tarjim.db"


def web_token_file(port: int) -> Path:
    """Where `tarjim web` leaves its page token for the desktop launcher (this user only)."""
    return app_data_dir() / f"web-{port}.token"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  url TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'video',
  state TEXT NOT NULL,
  format_sel TEXT DEFAULT '',
  progress REAL DEFAULT 0,
  speed TEXT DEFAULT '',
  eta TEXT DEFAULT '',
  out_dir TEXT DEFAULT '',
  files_json TEXT DEFAULT '[]',
  engine TEXT DEFAULT 'yt-dlp',
  engine_cmd_redacted TEXT DEFAULT '',
  error TEXT DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  opts_json TEXT DEFAULT '{}',
  pid INTEGER DEFAULT 0,
  run TEXT DEFAULT '',
  title TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS archive (
  id TEXT PRIMARY KEY, source TEXT DEFAULT '', added_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
  id TEXT PRIMARY KEY, url TEXT NOT NULL, title TEXT DEFAULT '',
  last_check REAL DEFAULT 0, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS presets (
  name TEXT PRIMARY KEY, opts_json TEXT NOT NULL, created_at REAL NOT NULL
);
"""

_COLS = ["id", "url", "kind", "state", "format_sel", "progress", "speed", "eta",
         "out_dir", "files_json", "engine", "engine_cmd_redacted", "error",
         "created_at", "updated_at", "opts_json", "pid", "run", "title"]


class Store:
    """Thin, synchronous SQLite store. Use as a context manager or call close()."""

    def __init__(self, db_path: os.PathLike | str | None = None):
        self.path = Path(db_path) if db_path is not None else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")  # wait, don't fail, on concurrent writes
        # WAL is a persistent db property; switching it on every open contends
        # under concurrency, so only switch when it isn't already WAL.
        if str(self.path) != ":memory:" and \
                self.conn.execute("PRAGMA journal_mode").fetchone()[0].lower() != "wal":
            try:
                self.conn.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                pass  # another connection set it at the same time
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(_SCHEMA)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(jobs)")}
        if "opts_json" not in cols:  # migrate databases created before job options were kept
            self.conn.execute("ALTER TABLE jobs ADD COLUMN opts_json TEXT DEFAULT '{}'")
        if "pid" not in cols:   # ... and before the owning process was recorded
            self.conn.execute("ALTER TABLE jobs ADD COLUMN pid INTEGER DEFAULT 0")
        if "run" not in cols:   # ... and which run of it (pids repeat across restarts)
            self.conn.execute("ALTER TABLE jobs ADD COLUMN run TEXT DEFAULT ''")
        if "title" not in cols:  # ... and before the video's title was kept
            self.conn.execute("ALTER TABLE jobs ADD COLUMN title TEXT DEFAULT ''")
        self.conn.commit()

    # ---- jobs -------------------------------------------------------------
    @staticmethod
    def _to_row(job: Job) -> dict:
        d = job.to_dict()
        d["files_json"] = json.dumps(d.pop("files"), ensure_ascii=False)
        d["opts_json"] = json.dumps(d.pop("opts"), ensure_ascii=False, default=str)
        return {k: d[k] for k in _COLS}

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Job:
        d = dict(row)
        d["files"] = json.loads(d.pop("files_json") or "[]")
        d["opts"] = json.loads(d.pop("opts_json", None) or "{}")
        return Job.from_dict(d)

    def save(self, job: Job) -> Job:
        row = self._to_row(job)
        placeholders = ",".join("?" for _ in _COLS)
        updates = ",".join(f"{c}=excluded.{c}" for c in _COLS if c != "id")
        self.conn.execute(
            f"INSERT INTO jobs ({','.join(_COLS)}) VALUES ({placeholders}) "  # nosec B608 (constant column names, ? params)
            f"ON CONFLICT(id) DO UPDATE SET {updates}",
            [row[c] for c in _COLS],
        )
        self.conn.commit()
        return job

    def update(self, job: Job) -> None:
        """Save a job that is already listed. One removed meanwhile stays removed."""
        row = self._to_row(job)
        cols = [c for c in _COLS if c != "id"]
        self.conn.execute(
            f"UPDATE jobs SET {','.join(f'{c}=?' for c in cols)} WHERE id=?",  # nosec B608 (constant column names, ? params)
            [*(row[c] for c in cols), row["id"]])
        self.conn.commit()

    def get(self, job_id: str) -> Job | None:
        r = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._from_row(r) if r else None

    def list(self, states: Iterable[JobState | str] | None = None) -> list[Job]:
        if states:
            vals = [s.value if isinstance(s, JobState) else str(s) for s in states]
            q = f"SELECT * FROM jobs WHERE state IN ({','.join('?' for _ in vals)}) ORDER BY created_at DESC"  # nosec B608 (? placeholders only)
            rows = self.conn.execute(q, vals).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
        return [self._from_row(r) for r in rows]

    def resumable(self) -> list[Job]:
        """Jobs that were in flight when the app stopped (for `tarjim resume`)."""
        return self.list(states=RESUMABLE)

    def fail_orphans(self, quiet_for: float = 6 * 3600) -> int:
        """Jobs left in flight by a process that is gone (the app was closed or crashed
        mid-download) become failed, so Retry can pick them up (.part files resume).
        Jobs another live process is running (a CLI, the Laravel queue) are left alone.
        A job with no recorded process (made before the pid was kept, e.g. by an older
        Tarjim still running during an upgrade) counts only once its last state change is
        ``quiet_for`` old: updated_at moves on transitions only, so this must outlast the
        longest download or burn. Remove still clears such a job sooner."""
        n = 0
        stale = time.time() - quiet_for
        for job in self.resumable():
            if job.pid == 0 and job.updated_at > stale:
                continue
            if not owner_alive(job.pid, job.run):
                job.state = JobState.FAILED      # any in-flight state; not a normal transition
                job.speed = job.eta = ""
                job.error = "interrupted: Tarjim stopped before it finished — Retry resumes it"
                self.save(job)
                n += 1
        return n

    def delete(self, job_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        self.conn.commit()
        return cur.rowcount > 0

    # ---- settings ---------------------------------------------------------
    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        self.conn.commit()

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    # ---- archive (skip already-downloaded) --------------------------------
    def archive_add(self, item_id: str, source: str = "") -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO archive(id,source,added_at) VALUES(?,?,?)",
            (item_id, source, time.time()))
        self.conn.commit()

    def archive_has(self, item_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM archive WHERE id=?", (item_id,)).fetchone() is not None

    def downloads(self) -> dict[tuple[str, str], str]:
        """Finished downloads: (options key, yt-dlp archive id) -> the file they left."""
        rows = self.conn.execute("SELECT id, source FROM archive WHERE id LIKE 'dl:%'").fetchall()
        return {tuple(r["id"].split(":", 2)[1:]): r["source"] for r in rows}

    def record_downloads(self, key: str, item_ids: list[str], path: str) -> None:
        """``path`` now holds this download: whatever used that name before is gone."""
        self.conn.execute("DELETE FROM archive WHERE id LIKE 'dl:%' AND source=?", (path,))
        self.conn.commit()
        for item in item_ids:
            self.archive_add(f"dl:{key}:{item}", source=path)

    # ---- subscriptions ----------------------------------------------------
    def save_subscription(self, sub: Subscription) -> Subscription:
        self.conn.execute(
            "INSERT INTO subscriptions(id,url,title,last_check,created_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET url=excluded.url, title=excluded.title, "
            "last_check=excluded.last_check",
            (sub.id, sub.url, sub.title, sub.last_check, sub.created_at))
        self.conn.commit()
        return sub

    def list_subscriptions(self) -> list[Subscription]:
        rows = self.conn.execute("SELECT * FROM subscriptions ORDER BY created_at DESC").fetchall()
        return [Subscription(**dict(r)) for r in rows]

    def get_subscription(self, sub_id: str) -> Subscription | None:
        r = self.conn.execute("SELECT * FROM subscriptions WHERE id=?", (sub_id,)).fetchone()
        return Subscription(**dict(r)) if r else None

    def remove_subscription(self, sub_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))
        self.conn.commit()
        return cur.rowcount > 0

    # ---- presets ----------------------------------------------------------
    def save_preset(self, name: str, opts: dict) -> None:
        self.conn.execute(
            "INSERT INTO presets(name,opts_json,created_at) VALUES(?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET opts_json=excluded.opts_json",
            (name, json.dumps(opts, ensure_ascii=False), time.time()))
        self.conn.commit()

    def get_preset(self, name: str) -> dict | None:
        r = self.conn.execute("SELECT opts_json FROM presets WHERE name=?", (name,)).fetchone()
        return json.loads(r["opts_json"]) if r else None

    def list_presets(self) -> list[tuple[str, dict]]:
        rows = self.conn.execute("SELECT name,opts_json FROM presets ORDER BY name").fetchall()
        return [(r["name"], json.loads(r["opts_json"])) for r in rows]

    def remove_preset(self, name: str) -> bool:
        cur = self.conn.execute("DELETE FROM presets WHERE name=?", (name,))
        self.conn.commit()
        return cur.rowcount > 0

    # ---- lifecycle --------------------------------------------------------
    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
