"""Time-window scheduling logic (pure)."""
from __future__ import annotations

import os
import sys
from datetime import datetime, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.schedule import parse_hhmm, seconds_until_start, within_window  # noqa: E402


def test_same_day_window():
    s, e = time(8, 0), time(18, 0)
    assert within_window(time(12, 0), s, e)
    assert within_window(time(8, 0), s, e)        # boundary
    assert not within_window(time(7, 59), s, e)
    assert not within_window(time(19, 0), s, e)


def test_overnight_window():
    s, e = time(23, 0), time(6, 0)
    assert within_window(time(2, 0), s, e)
    assert within_window(time(23, 30), s, e)
    assert not within_window(time(12, 0), s, e)


def test_seconds_until_start_later_today():
    assert seconds_until_start(datetime(2026, 1, 1, 10, 0, 0), time(14, 0)) == 4 * 3600


def test_seconds_until_start_rolls_to_tomorrow():
    assert seconds_until_start(datetime(2026, 1, 1, 20, 0, 0), time(6, 0)) == 10 * 3600


def test_parse_hhmm():
    assert parse_hhmm("07:30") == time(7, 30)
