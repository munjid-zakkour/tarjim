"""Subscriptions: a channel/playlist/RSS URL polled for new items, optionally
auto-downloading them. New-item detection is de-duplicated through the download
archive, so an item is queued at most once."""
from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from ..security import guard_url
from .job import JobState
from .ytdlp_info import ytdlp_list_entries

# url -> list of (entry_id, entry_url)
EntryLister = Callable[[str], "list[tuple[str, str]]"]


@dataclass
class Subscription:
    url: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    title: str = ""
    last_check: float = 0.0
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "last_check": self.last_check,
            "created_at": self.created_at,
        }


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
        """Return the entry URLs not downloaded yet; download them if ``download``.
        Only a finished download marks an entry as seen: looking is not taking."""
        new_urls: list[str] = []
        for eid, eurl in self.lister(sub.url):
            key = f"sub:{eid}"
            if self.store.archive_has(key):
                continue
            new_urls.append(eurl)
            if download and self.orch is not None:
                job = self.orch.run(self.orch.add(eurl), {})
                if job.state == JobState.COMPLETED:   # else the next check tries it again
                    self.store.archive_add(key, source=sub.url)
        sub.last_check = time.time()
        self.store.save_subscription(sub)
        return new_urls

    def check_all(self, download: bool = False) -> dict[str, list[str]]:
        return {s.id: self.check(s, download=download) for s in self.list()}
