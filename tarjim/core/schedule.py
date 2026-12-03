"""Time-window scheduling helpers (pure, testable).

A window is START-END (HH:MM). Same-day (08:00-18:00) or overnight
(23:00-06:00). Used by `tarjim schedule` to hold downloads until off-peak.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from datetime import time as dtime


def parse_hhmm(s: str) -> dtime:
    h, m = s.strip().split(":")
    return dtime(int(h), int(m))


def within_window(now: dtime, start: dtime, end: dtime) -> bool:
    if start <= end:
        return start <= now <= end          # same-day window
    return now >= start or now <= end        # overnight window


def seconds_until_start(now: datetime, start: dtime) -> int:
    """Seconds from `now` until the next occurrence of time-of-day `start`."""
    target = now.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return int((target - now).total_seconds())
