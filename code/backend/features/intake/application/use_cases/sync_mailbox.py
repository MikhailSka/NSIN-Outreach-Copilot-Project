"""SyncMailbox use-case — incremental Gmail sync with cursor persistence (ADR-014).

Wraps :class:`PollAndCapture` with the stored poll cursor so a sync resumes where the
last one stopped: read the cursor, fetch only messages **after** it ("the
difference"), capture them, then persist the **new cursor** (the newest
``internalDate`` ingested). The cursor write happens only on success; a
:class:`~shared.errors.ProviderError` from the poll propagates (FR-02 #3: the failure
is surfaced, never swallowed) and leaves the stored cursor untouched.

The first-sync **history import** is a separate, staged flow
(:mod:`features.intake.application.use_cases.import_history`); this use-case is purely
the ongoing incremental sync, so the transport layer (``POST /intake/poll``) stays thin.
"""

from __future__ import annotations

from features.intake.application.ports.outbound import MailCursorStore
from features.intake.application.use_cases.poll_and_capture import (
    PollAndCapture,
    PollResult,
    ProgressCallback,
)


class SyncMailbox:
    """Sync the mailbox incrementally from the persisted cursor."""

    def __init__(self, cursor_store: MailCursorStore, poll: PollAndCapture) -> None:
        self._cursor_store = cursor_store
        self._poll = poll

    async def execute(
        self, *, on_progress: ProgressCallback | None = None
    ) -> PollResult:
        """Run one incremental sync, optionally reporting per-message progress.

        ``on_progress`` is threaded down to :meth:`PollAndCapture.execute` so the
        ADR-014 background sync runner can advance the in-memory ``SyncProgressStore``
        as each message is routed. It defaults to ``None`` (the blocking
        ``POST /intake/poll`` path), leaving the cursor-read → poll → cursor-write flow
        unchanged.
        """
        cursor = await self._cursor_store.get()
        result = await self._poll.execute(cursor=cursor, on_progress=on_progress)
        await self._cursor_store.set(result.new_cursor)
        return result
