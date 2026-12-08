"""Subscription manager — poll channels/playlists/RSS for new items and
optionally auto-download them. New-item detection is de-duplicated through the
download archive, so an item is queued at most once.
"""
from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable

from ..security import engine_args, guard_url
from .subscription import Subscription

# url -> list of (entry_id, entry_url)
EntryLister = Callable[[str], "list[tuple[str, str]]"]


def ytdlp_list_entries(url: str, binary: str = "yt-dlp") -> list[tuple[str, str]]:
    """List a playlist/channel's entries without downloading (flat)."""
    guard_url(url)
    argv = engine_args(
        [binary, "--flat-playlist", "--no-warnings", "--ignore-config",
         "--print", "%(id)s\t%(webpage_url)s"],
        [url],
    )
    out = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    entries: list[tuple[str, str]] = []
    for line in out.stdout.splitlines():
        if "\t" in line:
            eid, eurl = line.split("\t", 1)
            eid, eurl = eid.strip(), eurl.strip()
            if eid and eurl:
                entries.append((eid, eurl))
    return entries


def ytdlp_formats(url: str, binary: str = "yt-dlp") -> list[int]:
    """Real video heights this URL offers, highest first (for the quality picker)."""
    guard_url(url)
    argv = engine_args(
        [binary, "-J", "--no-playlist", "--no-warnings", "--ignore-config"], [url])
    out = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    try:
        info = json.loads(out.stdout)
    except (json.JSONDecodeError, ValueError):
        return []
    heights = {int(f["height"]) for f in (info.get("formats") or [])
               if f.get("height") and f.get("vcodec") not in (None, "none")}
    return sorted(heights, reverse=True)


class SubscriptionManager:
    def __init__(self, store, orchestrator=None, lister: EntryLister | None = None):
        self.store = store
        self.orch = orchestrator
        self.lister = lister or ytdlp_list_entries

    def add(self, url: str, title: str = "") -> Subscription:
        guard_url(url)
        return self.store.save_subscription(Subscription(url=url, title=title))

    def list(self) -> list[Subscription]:
        return self.store.list_subscriptions()

    def remove(self, sub_id: str) -> bool:
        return self.store.remove_subscription(sub_id)

    def check(self, sub: Subscription, download: bool = False) -> list[str]:
        """Return the new entry URLs since last check; queue them if download."""
        new_urls: list[str] = []
        for eid, eurl in self.lister(sub.url):
            key = f"sub:{eid}"
            if self.store.archive_has(key):
                continue
            self.store.archive_add(key, source=sub.url)
            new_urls.append(eurl)
            if download and self.orch is not None:
                job = self.orch.add(eurl)
                self.orch.run(job, {})
        sub.last_check = time.time()
        self.store.save_subscription(sub)
        return new_urls

    def check_all(self, download: bool = False) -> dict[str, list[str]]:
        return {s.id: self.check(s, download=download) for s in self.list()}
