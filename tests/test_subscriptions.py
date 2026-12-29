"""Subscription store + manager tests (fake lister, no network)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tarjim.core.orchestrator import Orchestrator  # noqa: E402
from tarjim.core.subscriptions import Subscription, SubscriptionManager  # noqa: E402
from tarjim.engines.base import EngineResult  # noqa: E402
from tarjim.security import UnsafeURL  # noqa: E402
from tarjim.store import Store  # noqa: E402


def test_store_subscription_crud():
    with Store(":memory:") as st:
        s = Subscription(url="https://ch/feed", title="Ch")
        st.save_subscription(s)
        assert st.get_subscription(s.id).title == "Ch"
        assert len(st.list_subscriptions()) == 1
        assert st.remove_subscription(s.id) is True
        assert st.get_subscription(s.id) is None


def test_manager_add_guards_url():
    with Store(":memory:") as st:
        mgr = SubscriptionManager(st)
        for bad in ("-x", "ftp://h/x", ""):
            with pytest.raises(UnsafeURL):
                mgr.add(bad)


def test_a_plain_check_leaves_the_items_for_download():
    class FakeEng:
        name = "fake"

        def download(self, *a, **k):
            return EngineResult(ok=True, files=["/x/f.mp4"])

    entries = [("a", "https://v/a"), ("b", "https://v/b")]
    with Store(":memory:") as st:
        mgr = SubscriptionManager(st, Orchestrator(st, ".", ytdlp=FakeEng(), http=FakeEng()),
                                  lister=lambda url: list(entries))
        sub = mgr.add("https://ch/feed")
        both = ["https://v/a", "https://v/b"]
        assert mgr.check(sub) == both and not st.list()           # only looks
        assert mgr.check(sub, download=True) == both and len(st.list()) == 2
        assert mgr.check(sub) == []                               # downloaded: not new any more
        entries.append(("c", "https://v/c"))
        assert mgr.check(sub) == ["https://v/c"]                  # only the new one
        assert st.get_subscription(sub.id).last_check > 0


def test_check_download_queues_jobs():
    class FakeEng:
        name = "fake"

        def download(self, *a, **k):
            return EngineResult(ok=True, files=["/x/f.mp4"])

    with Store(":memory:") as st:
        orch = Orchestrator(st, ".", ytdlp=FakeEng(), http=FakeEng())
        mgr = SubscriptionManager(st, orch, lister=lambda u: [("a", "https://v/a")])
        sub = mgr.add("https://ch/feed")
        mgr.check(sub, download=True)
        jobs = st.list()
        assert len(jobs) == 1 and jobs[0].state.value == "completed"


def test_failed_download_is_retried_next_check():
    results = [EngineResult(ok=False, error="network"), EngineResult(ok=True, files=["/x/f.mp4"])]

    class FakeEng:
        name = "fake"

        def download(self, *a, **k):
            return results.pop(0)

    with Store(":memory:") as st:
        orch = Orchestrator(st, ".", ytdlp=FakeEng(), http=FakeEng())
        mgr = SubscriptionManager(st, orch, lister=lambda u: [("a", "https://v/a")])
        sub = mgr.add("https://ch/feed")
        assert mgr.check(sub, download=True) == ["https://v/a"]    # failed: not archived
        assert mgr.check(sub, download=True) == ["https://v/a"]    # so it's tried again
        assert mgr.check(sub, download=True) == []                 # done now
        assert [j.state.value for j in st.list()].count("completed") == 1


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
