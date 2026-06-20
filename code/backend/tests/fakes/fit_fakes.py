"""In-memory fake for the FlagRepository outbound port (FR-08).

Used by unit tests for ComputeFlags / UpdateFlag use-cases. Implements the
FlagRepository protocol without any I/O. State is stored in a plain list.
IDs and created_at timestamps are assigned with uuid4() / datetime.now(UTC)
to mirror what the real Postgres adapter does.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

# Production modules — do not exist yet (RED phase).
from features.fit.domain.models import Flag


class InMemoryFlagRepository:
    """Implements FlagRepository Protocol (async).

    ``replace_all`` deletes all existing flags for the conversation, then
    inserts the new batch — mirroring the real Postgres adapter's delete+insert
    behaviour.
    """

    def __init__(self) -> None:
        self._records: list[Flag] = []

    async def list_by_conversation(self, conversation_id: UUID) -> list[Flag]:
        return [f for f in self._records if f.conversation_id == conversation_id]

    async def replace_all(
        self, conversation_id: UUID, flags: list[Flag]
    ) -> list[Flag]:
        # Delete existing flags for this conversation.
        self._records = [f for f in self._records if f.conversation_id != conversation_id]
        # Assign server-side fields and insert.
        now = datetime.now(UTC)
        persisted: list[Flag] = []
        for flag in flags:
            p = replace(flag, id=uuid4(), created_at=now)
            self._records.append(p)
            persisted.append(p)
        return persisted

    async def add(self, flag: Flag) -> Flag:
        # Single insert that leaves existing flags intact (mirrors the Postgres
        # adapter); used by the FR-11 duplicate suggester.
        p = replace(flag, id=uuid4(), created_at=datetime.now(UTC))
        self._records.append(p)
        return p

    async def get(self, flag_id: UUID) -> Flag | None:
        for f in self._records:
            if f.id == flag_id:
                return f
        return None

    async def update(self, flag: Flag) -> Flag:
        for i, f in enumerate(self._records):
            if f.id == flag.id:
                self._records[i] = flag
                return flag
        raise ValueError(f"Flag {flag.id} not found in fake repository.")

    # Convenience helpers for assertions in tests.
    def all_flags(self) -> list[Flag]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)
