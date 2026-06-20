"""In-memory Gmail incremental-sync progress store (FR-02 / ADR-014 background sync).

The incremental sync (``POST /intake/sync/start``) now runs as a fire-and-forget
background task — mirroring the SET-2 background pull — so the request returns at once
and a poll endpoint reports live progress. This module is that seam: a tiny
process-local store holding the **single** active sync's :class:`SyncProgress`, plus the
background ``asyncio.Task`` driving it (held only to keep a strong reference so the loop
isn't garbage-collected mid-run).

Why a single row (not a dict keyed like the pull store): there is exactly one mailbox
and one user (ADR-010), so at most one incremental sync runs at a time. A fresh
``begin`` simply replaces the prior snapshot, and ``snapshot`` always returns the latest
one (or a default "never ran" row).

PROCESS-LOCAL by design: the state lives in this single FastAPI process's memory, not a
shared cache or the database — intentional and sufficient for this single-user,
locally-run app (ADR-010). A restart loses in-flight progress, which is acceptable: the
sync simply re-runs (it is idempotent by ``external_id``). Because asyncio runs the event
loop on a single thread, the mutating methods need no locks.

The store is wired as a composition-provided singleton (``get_sync_progress_store``) so
every request sees the same instance, exactly mirroring ``get_pull_progress_store``. A
module-level :data:`sync_progress_store` backs that singleton.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class SyncProgress:
    """A snapshot of the active incremental sync (FR-02 / ADR-014).

    Mutable on purpose — the :class:`SyncProgressStore` updates the live row in place
    as the sync processes messages. ``processed`` is how many messages the sync has
    routed so far; ``found`` is the total it has to process when known up-front (0 when
    unknown, so the UI shows an indeterminate bar). ``captured`` / ``discarded`` /
    ``skipped`` mirror :class:`~features.intake.application.use_cases.poll_and_capture.PollResult`
    — recruitment messages opened a conversation, non-recruitment noise was read and
    thrown away, already-ingested messages were skipped. ``running`` is True while the
    sync is in flight; ``done`` flips True when it finishes (success OR failure), ``ok``
    then says which, and ``error`` carries the reason on failure.
    """

    running: bool = False
    processed: int = 0
    found: int = 0
    captured: int = 0
    discarded: int = 0
    skipped: int = 0
    done: bool = False
    ok: bool = False
    error: str | None = None


class SyncProgressStore:
    """Process-local registry of the in-flight + last-finished incremental sync.

    Single-asyncio-process store: one current :class:`SyncProgress` row, plus a held
    background ``asyncio.Task`` so the task keeps a strong reference and is not collected
    while it runs. No locks are needed because the event loop is single-threaded
    (ADR-010). Wired as a composition singleton so the start use-case and the progress
    endpoint share one instance.
    """

    def __init__(self) -> None:
        self._current: SyncProgress | None = None
        self._task: asyncio.Task[None] | None = None

    def begin(self) -> SyncProgress:
        """Register a fresh sync, resetting any prior snapshot, and mark it running."""
        progress = SyncProgress(running=True)
        self._current = progress
        return progress

    def advance(
        self,
        *,
        processed: int,
        captured: int,
        discarded: int,
        skipped: int,
        found: int = 0,
    ) -> None:
        """Record the latest tick for an in-flight sync (per message or per batch).

        A no-op if there is no active row, or if the sync is no longer ``running`` (e.g.
        a tick arrived after ``finish``, which clears ``running`` first), so a late event
        never resurrects a completed sync. ``found`` is only raised, never lowered, so a
        later 0 (unknown) doesn't erase a known total. (``running == False`` is the
        finished sentinel here — the analogue of the pull store's ``done`` check.)
        """
        current = self._current
        if current is None or not current.running:
            return
        current.processed = processed
        current.captured = captured
        current.discarded = discarded
        current.skipped = skipped
        if found > current.found:
            current.found = found

    def finish(
        self,
        *,
        ok: bool,
        captured: int,
        discarded: int,
        skipped: int,
        error: str | None = None,
    ) -> None:
        """Mark the sync complete (success or failure) so polling can stop.

        Records the final counts so the UI shows the outcome even if it missed the last
        ``advance``. ``processed`` settles at the sum of the three routed buckets.
        """
        current = self._current
        if current is None:
            current = SyncProgress()
            self._current = current
        current.running = False
        current.done = True
        current.ok = ok
        current.error = error
        current.captured = captured
        current.discarded = discarded
        current.skipped = skipped
        current.processed = captured + discarded + skipped

    def snapshot(self) -> SyncProgress:
        """Return the current sync's progress, or a "never ran" default when unknown.

        The poll endpoint always has something to map: an idle/never-run store yields a
        not-running, not-done row so the UI simply shows no active sync.
        """
        if self._current is None:
            return SyncProgress()
        return self._current

    def track_task(self, task: asyncio.Task[None]) -> None:
        """Hold a strong ref to the background sync task so it isn't collected."""
        self._task = task


# Module-level singleton instance backing the composition-provided seam. One per process
# (ADR-010) — see ``get_sync_progress_store`` in the composition root.
sync_progress_store = SyncProgressStore()
