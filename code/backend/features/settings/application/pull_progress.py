"""In-memory Ollama pull-progress store (SET-2 / FR-14 background pull).

The background-pull design (replacing the old blocking, 10-minute-capped pull)
needs somewhere to record live download progress that the ``GET
/settings/ollama/pull/progress`` poll endpoint can read. This module is that
seam: a tiny process-local store mapping a model tag to its latest
:class:`PullProgress`, plus the background ``asyncio.Task`` driving it (held only
to keep a strong reference so the loop isn't garbage-collected mid-pull).

PROCESS-LOCAL by design: the state lives in this single FastAPI process's memory,
not a shared cache or the database. That is intentional and sufficient for this
single-user, locally-run app (ADR-010) — there is exactly one worker and one
user, so no cross-process coordination is needed. A restart loses in-flight
progress, which is acceptable: the user simply re-pulls. Because asyncio runs the
event loop on a single thread, the mutating methods need no locks.

The store is wired as a composition-provided singleton
(``get_pull_progress_store``) so every request sees the same instance, mirroring
how the model catalog is provided. A module-level
:data:`pull_progress_store` backs that singleton.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class PullProgress:
    """A snapshot of one model's download progress (SET-2 background pull).

    Mutable on purpose — the :class:`PullProgressStore` updates the live row in
    place as Ollama emits events. ``status`` is the latest Ollama status line
    (e.g. ``"pulling manifest"``, ``"downloading"``, ``"success"``).
    ``completed`` / ``total`` are byte counts for the current layer (``total`` is
    0 until Ollama reports a sized layer, so the UI shows an indeterminate bar).
    ``done`` flips True when the pull finishes (success OR failure); ``ok`` then
    says which, and ``error`` carries the reason on failure.
    """

    model: str
    status: str = ""
    completed: int = 0
    total: int = 0
    done: bool = False
    ok: bool = False
    error: str | None = None


class PullProgressStore:
    """Process-local registry of in-flight + finished Ollama pulls (SET-2 / FR-14).

    Single-asyncio-process store: one dict of progress rows keyed by model tag,
    plus a parallel dict holding each pull's background ``asyncio.Task`` so the
    task keeps a strong reference and is not collected while it runs. No locks are
    needed because the event loop is single-threaded (ADR-010). It is wired as a
    composition singleton so the start use-case and the progress endpoint share
    one instance.
    """

    def __init__(self) -> None:
        self._progress: dict[str, PullProgress] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def begin(self, model: str) -> PullProgress:
        """Register a fresh pull for ``model``, resetting any prior row."""
        progress = PullProgress(model=model, status="starting")
        self._progress[model] = progress
        return progress

    def update(
        self, model: str, *, status: str, completed: int, total: int
    ) -> None:
        """Record the latest progress tick for an in-flight pull.

        A no-op if the model has no active row (e.g. progress arrived after a
        ``finish``) so a late event never resurrects a completed pull.
        """
        current = self._progress.get(model)
        if current is None:
            return
        current.status = status
        current.completed = completed
        current.total = total

    def finish(self, model: str, *, ok: bool, error: str | None) -> None:
        """Mark a pull complete (success or failure) so polling can stop."""
        current = self._progress.get(model)
        if current is None:
            current = PullProgress(model=model)
            self._progress[model] = current
        current.done = True
        current.ok = ok
        current.error = error
        if ok and error is None and not current.status:
            current.status = "success"

    def get(self, model: str) -> PullProgress:
        """Return ``model``'s progress, or a sensible default when unknown.

        An unknown tag (never pulled, or lost to a restart) yields a not-done
        ``status="unknown"`` row so the poll endpoint always has something to map.
        """
        current = self._progress.get(model)
        if current is None:
            return PullProgress(model=model, status="unknown", done=False)
        return current

    def active(self) -> PullProgress | None:
        """Return the first still-in-flight pull (``not done``), else ``None``.

        Lets the UI re-attach to a download after a navigate-away/back: the
        settings page asks "is anything pulling?" on mount and resumes its progress
        bar. Iterates the dict in insertion order, so the earliest-started in-flight
        pull wins; a finished (success or failure) row is skipped. Pure in-memory read.
        """
        for progress in self._progress.values():
            if not progress.done:
                return progress
        return None

    def track_task(self, model: str, task: asyncio.Task[None]) -> None:
        """Hold a strong ref to the background pull task so it isn't collected."""
        self._tasks[model] = task


# Module-level singleton instance backing the composition-provided seam. One per
# process (ADR-010) — see ``get_pull_progress_store`` in the composition root.
pull_progress_store = PullProgressStore()
