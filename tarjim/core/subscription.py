"""Subscription model — a channel/playlist/RSS URL to poll for new items."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field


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
