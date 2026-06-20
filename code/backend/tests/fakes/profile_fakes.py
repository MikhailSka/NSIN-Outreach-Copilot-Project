"""In-memory fakes that implement the outbound ports from
``features.profile.application.ports.outbound``.

These are the test doubles used by unit tests for the profile feature (FR-01 /
RW-3). They satisfy the Protocols without touching any I/O, database, or
filesystem.
"""

from __future__ import annotations

import builtins
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from features.profile.domain.models import Goals, Profile
from shared.db.enums import ProfileFormat
from shared.errors import NotFoundError


class FakeDocumentExtractor:
    """Sync extractor that returns the pre-configured text.

    ``text`` is returned verbatim regardless of format/content bytes.
    Pass ``text=""`` to simulate an extractor returning empty text (scanned PDF
    or unreadable document).
    """

    def __init__(self, text: str = "Extracted CV text") -> None:
        self._text = text

    # Implements DocumentTextExtractor Protocol (sync).
    def extract(self, content: bytes, fmt: ProfileFormat) -> str:  # noqa: ARG002
        return self._text


class InMemoryProfileRepository:
    """In-memory implementation of the RW-3 ``ProfileRepository``.

    Stores multiple documents; ``add`` never deactivates an existing one. Insertion
    order is tracked so ``list`` can return newest-first, mirroring the SQL adapter.
    """

    def __init__(self) -> None:
        self._records: dict[UUID, Profile] = {}
        # Monotonic counter approximating created_at ordering for ``list``.
        self._seq: dict[UUID, int] = {}
        self._next_seq = 0

    # Implements ProfileRepository Protocol (async).

    async def add(self, profile: Profile) -> Profile:
        now = datetime.now(UTC)
        assigned = replace(
            profile,
            id=uuid4(),
            parsed_at=now,
            created_at=now,
            updated_at=now,
        )
        self._records[assigned.id] = assigned  # type: ignore[index]
        self._seq[assigned.id] = self._next_seq  # type: ignore[index]
        self._next_seq += 1
        return assigned

    async def list(self) -> builtins.list[Profile]:
        # Newest first (highest sequence number first).
        return sorted(
            self._records.values(),
            key=lambda p: self._seq[p.id],  # type: ignore[index]
            reverse=True,
        )

    async def get(self, document_id: UUID) -> Profile | None:
        return self._records.get(document_id)

    async def delete(self, document_id: UUID) -> None:
        if document_id not in self._records:
            raise NotFoundError(f"Document {document_id} not found")
        del self._records[document_id]
        del self._seq[document_id]

    async def get_grounding_text(self) -> str:
        # Concatenate the raw_text of every active document, each prefixed with a
        # short header, separated by blank lines (newest first, matching ``list``).
        parts = [
            f"# {p.doc_type.value}: {p.filename}\n{p.raw_text}"
            for p in await self.list()
            if p.is_active
        ]
        return "\n\n".join(parts)

    # Convenience helpers for assertions in tests.

    def all_documents(self) -> builtins.list[Profile]:
        return list(self._records.values())

    def active_count(self) -> int:
        return sum(1 for p in self._records.values() if p.is_active)


class InMemoryGoalsRepository:
    """In-memory implementation of GoalsRepository for unit tests.

    Upsert semantics: only one Goals record is kept; repeated calls overwrite
    it while preserving the id (assigned on first insert).
    """

    def __init__(self) -> None:
        self._goals: Goals | None = None

    # Implements GoalsRepository Protocol (async).

    async def get(self) -> Goals | None:
        return self._goals

    async def upsert(self, goals: Goals) -> Goals:
        if self._goals is None:
            # First save — assign a new id and timestamps.
            saved = replace(
                goals,
                id=uuid4(),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        else:
            # Subsequent save — preserve existing id, bump updated_at.
            saved = replace(
                goals,
                id=self._goals.id,
                created_at=self._goals.created_at,
                updated_at=datetime.now(UTC),
            )
        self._goals = saved
        return saved
