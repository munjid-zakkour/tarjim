"""Core job + state-machine tests (standalone or pytest)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tarjim.core.job import InvalidTransition, Job, can_transition  # noqa: E402
from tarjim.core.job import JobState as S


def test_happy_path():
    j = Job(url="https://x.com/v")
    assert j.state is S.QUEUED and not j.is_terminal and j.is_resumable
    for nxt in (S.PROBING, S.READY, S.DOWNLOADING, S.POSTPROCESSING, S.COMPLETED):
        j.transition(nxt)
    assert j.state is S.COMPLETED and j.is_terminal and not j.is_resumable


def test_pause_resume_cycle():
    j = Job(url="u")
    j.transition(S.PROBING).transition(S.READY).transition(S.DOWNLOADING)
    j.transition(S.PAUSED)
    assert j.state is S.PAUSED and j.is_resumable
    j.transition(S.DOWNLOADING)
    assert j.state is S.DOWNLOADING


def test_retry_from_failed():
    j = Job(url="u")
    j.transition(S.PROBING).transition(S.FAILED)
    assert can_transition(S.FAILED, S.QUEUED)
    j.transition(S.QUEUED)
    assert j.state is S.QUEUED


def test_cancel_from_active_states():
    for start in (S.QUEUED, S.PROBING, S.READY, S.DOWNLOADING, S.PAUSED, S.POSTPROCESSING):
        assert can_transition(start, S.CANCELED), start


def test_invalid_transitions_raise():
    j = Job(url="u")                       # QUEUED
    for bad in (S.DOWNLOADING, S.COMPLETED, S.READY, S.PAUSED):
        try:
            Job(url="u").transition(bad)
            assert False, f"QUEUED→{bad} should be illegal"
        except InvalidTransition:
            pass
    # terminal states have no outgoing transitions
    for term in (S.COMPLETED, S.CANCELED):
        for to in list(S):
            assert not can_transition(term, to), f"{term}→{to} must be illegal"


def test_roundtrip_dict():
    j = Job(url="https://x/y", kind="playlist", files=["a.mp4", "b.srt"])
    j.transition(S.PROBING)
    j2 = Job.from_dict(j.to_dict())
    assert j2.id == j.id and j2.state is S.PROBING and j2.files == ["a.mp4", "b.srt"]
    assert j2.kind == "playlist"


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1; print(f"  FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns)-bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(_run())
