"""Unit tests for the in-memory ``SyncProgressStore`` (FR-02 / ADR-014 background sync).

The store is the process-local seam the background incremental sync writes to and the
``GET /intake/sync/progress`` endpoint reads — mirroring the SET-2 ``PullProgressStore``.
These tests pin its small contract directly (no DB, no network):

- ``begin`` resets and marks running; ``snapshot`` returns the live row.
- ``advance`` updates the running buckets in place and only ever raises ``found``.
- a tick after ``finish`` (or before ``begin``) is a no-op — a late event never
  resurrects a completed sync.
- ``finish`` settles the final counts + outcome (``ok`` / ``error``) and clears running.
- a never-run store returns a sensible not-running, not-done default.
"""

from __future__ import annotations

from features.intake.application.sync_progress import SyncProgress, SyncProgressStore


class TestBeginAndSnapshot:
    def test_default_is_idle(self) -> None:
        store = SyncProgressStore()
        snap = store.snapshot()
        assert snap.running is False
        assert snap.done is False
        assert snap.processed == 0
        assert snap.found == 0

    def test_begin_marks_running(self) -> None:
        store = SyncProgressStore()
        progress = store.begin()
        assert isinstance(progress, SyncProgress)
        assert store.snapshot().running is True
        assert store.snapshot().done is False

    def test_begin_resets_prior_snapshot(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.finish(ok=True, captured=3, discarded=1, skipped=0)
        # A fresh sync wipes the previous finished row.
        store.begin()
        snap = store.snapshot()
        assert snap.running is True
        assert snap.done is False
        assert snap.captured == 0
        assert snap.processed == 0


class TestAdvance:
    def test_updates_buckets_in_place(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.advance(processed=2, captured=1, discarded=1, skipped=0, found=5)
        snap = store.snapshot()
        assert snap.processed == 2
        assert snap.captured == 1
        assert snap.discarded == 1
        assert snap.found == 5
        assert snap.running is True

    def test_found_is_only_raised_never_lowered(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.advance(processed=1, captured=1, discarded=0, skipped=0, found=10)
        # A later tick reporting an unknown/lower total must not erase the known one.
        store.advance(processed=2, captured=2, discarded=0, skipped=0, found=0)
        assert store.snapshot().found == 10

    def test_advance_before_begin_is_noop(self) -> None:
        store = SyncProgressStore()
        store.advance(processed=1, captured=1, discarded=0, skipped=0, found=3)
        snap = store.snapshot()
        assert snap.processed == 0
        assert snap.running is False

    def test_advance_after_finish_is_noop(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.finish(ok=True, captured=1, discarded=0, skipped=0)
        # A straggler progress tick must NOT resurrect a completed sync.
        store.advance(processed=99, captured=99, discarded=0, skipped=0, found=99)
        snap = store.snapshot()
        assert snap.done is True
        assert snap.processed == 1
        assert snap.captured == 1


class TestFinish:
    def test_records_success_counts_and_clears_running(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.finish(ok=True, captured=2, discarded=3, skipped=1)
        snap = store.snapshot()
        assert snap.running is False
        assert snap.done is True
        assert snap.ok is True
        assert snap.error is None
        assert snap.captured == 2
        assert snap.discarded == 3
        assert snap.skipped == 1
        # processed settles at the sum of the routed buckets.
        assert snap.processed == 6

    def test_records_failure_with_error(self) -> None:
        store = SyncProgressStore()
        store.begin()
        store.finish(
            ok=False, captured=0, discarded=0, skipped=0, error="Gmail auth expired"
        )
        snap = store.snapshot()
        assert snap.done is True
        assert snap.ok is False
        assert snap.error == "Gmail auth expired"
        assert snap.running is False

    def test_finish_without_begin_still_records(self) -> None:
        # A defensive finish on a never-begun store creates a finished row rather than
        # raising (the runner always begins first, but the store stays robust).
        store = SyncProgressStore()
        store.finish(ok=True, captured=0, discarded=0, skipped=0)
        assert store.snapshot().done is True
