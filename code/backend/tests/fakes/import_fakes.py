"""In-memory fakes for the staged Gmail import (FR-02 / ADR-014).

``InMemoryImportedEmailStore`` implements the intake ``ImportedEmailStore`` Protocol
without a database, mirroring the Postgres adapter's semantics: ``store_pending`` is
idempotent by ``external_id``, ``next_pending`` / ``next_relevant`` hand back rows in
recency order, ``mark`` advances a row's status, ``counts`` aggregates by status, and
``newest_cursor`` is the epoch-seconds of the newest loaded message.

``InMemoryMailCursorStore`` records cursor writes for assertions.
"""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

from features.intake.application.ports.outbound import (
    ImportCounts,
    ImportedEmail,
    ImportedMessage,
)
from shared.mail.port import RawThread


class InMemoryImportedEmailStore:
    """Implements the ``ImportedEmailStore`` Protocol in memory."""

    def __init__(self) -> None:
        self._rows: list[ImportedEmail] = []

    async def store_pending(self, threads: list[RawThread]) -> int:
        existing = {row.external_id for row in self._rows}
        stored = 0
        for thread in threads:
            if thread.thread_id in existing:
                continue
            existing.add(thread.thread_id)
            self._rows.append(
                ImportedEmail(
                    id=uuid4(),
                    external_id=thread.thread_id,
                    from_address=thread.from_address,
                    subject=thread.subject,
                    body=thread.preview,
                    received_at=thread.received_at,
                    status="pending",
                    messages=tuple(
                        ImportedMessage(
                            external_id=m.external_id,
                            direction=m.direction,
                            from_address=m.from_address,
                            body=m.body,
                            sent_at=m.sent_at,
                        )
                        for m in thread.messages
                    ),
                )
            )
            stored += 1
        return stored

    def _next(self, status: str, limit: int) -> list[ImportedEmail]:
        rows = [r for r in self._rows if r.status == status]
        rows.sort(key=lambda r: r.received_at, reverse=True)
        return rows[:limit]

    async def next_pending(self, limit: int) -> list[ImportedEmail]:
        return self._next("pending", limit)

    async def next_relevant(self, limit: int) -> list[ImportedEmail]:
        return self._next("relevant", limit)

    async def mark(
        self, email_id: UUID, status: str, conversation_id: UUID | None = None
    ) -> None:
        self._rows = [
            replace(r, status=status) if r.id == email_id else r for r in self._rows
        ]

    async def counts(self) -> ImportCounts:
        def n(status: str) -> int:
            return sum(1 for r in self._rows if r.status == status)

        return ImportCounts(
            total=len(self._rows),
            pending=n("pending"),
            relevant=n("relevant"),
            not_relevant=n("not_relevant"),
            analyzed=n("analyzed"),
        )

    async def newest_cursor(self) -> str | None:
        if not self._rows:
            return None
        newest = max(r.received_at for r in self._rows)
        return str(int(newest.timestamp()))

    async def delete_all(self) -> int:
        # FR-18 reset: drop every staged row, returning how many were removed.
        removed = len(self._rows)
        self._rows = []
        return removed


class InMemoryMailCursorStore:
    """Implements the intake ``MailCursorStore`` Protocol in memory."""

    def __init__(self, cursor: str | None = None) -> None:
        self._cursor = cursor
        self.sets: list[str | None] = []

    async def get(self) -> str | None:
        return self._cursor

    async def set(self, cursor: str | None) -> None:
        self._cursor = cursor
        self.sets.append(cursor)
