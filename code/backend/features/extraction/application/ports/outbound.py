"""Outbound port for the extraction feature (hexagonal boundary, ADR-003).

This ``typing.Protocol`` is the contract the application layer depends on; the
Postgres adapter in ``adapters/outbound/postgres`` implements it, and the
in-memory fake in ``tests/fakes`` implements it for unit tests. Every signature
speaks **only** the domain ``Extraction``, scalars and UUIDs — never an ORM model
or ``AsyncSession``.

``@runtime_checkable`` mirrors ``shared/llm/port.py`` and the tracking ports so
adapters can be asserted against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.extraction.domain.models import Extraction


@runtime_checkable
class ExtractionRepository(Protocol):
    """Persistence for the 1:1 conversation extraction (FR-05)."""

    async def get_by_conversation(self, conversation_id: UUID) -> Extraction | None: ...

    async def upsert(self, extraction: Extraction) -> Extraction: ...
