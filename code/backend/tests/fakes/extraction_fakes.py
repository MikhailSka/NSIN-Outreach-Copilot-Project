"""In-memory fakes for the extraction feature's outbound ports.

Used by unit tests for FR-05 use-cases. Implements the
``ExtractionRepository`` protocol without any I/O. State is stored in a plain
dict keyed by ``conversation_id``. IDs and timestamps are assigned with
``uuid4()`` / ``datetime.now(UTC)`` to mirror what the real Postgres adapter
does.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

# The domain model and port will be created by the implementer (RED right now).
from features.extraction.domain.models import Extraction
from features.extraction.application.ports.outbound import ExtractionRepository  # noqa: F401


class InMemoryExtractionRepository:
    """Implements ExtractionRepository Protocol (async).

    ``upsert`` creates a new record when none exists for the conversation, or
    replaces the existing one (mimicking the UNIQUE constraint + ON CONFLICT
    behaviour of the real repo).
    """

    def __init__(self) -> None:
        self._records: dict[UUID, Extraction] = {}

    async def get_by_conversation(self, conversation_id: UUID) -> Extraction | None:
        return self._records.get(conversation_id)

    async def upsert(self, extraction: Extraction) -> Extraction:
        now = datetime.now(UTC)
        if extraction.id is None:
            # New record — assign server-side fields.
            persisted = replace(
                extraction,
                id=uuid4(),
                created_at=now,
                updated_at=now,
            )
        else:
            # Update path — bump updated_at.
            persisted = replace(extraction, updated_at=now)
        self._records[persisted.conversation_id] = persisted
        return persisted

    # -----------------------------------------------------------------------
    # Convenience helpers for assertions in tests.
    # -----------------------------------------------------------------------

    def all_extractions(self) -> list[Extraction]:
        return list(self._records.values())

    def count(self) -> int:
        return len(self._records)
