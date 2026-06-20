"""Outbound ports for the profile feature (hexagonal boundary, ADR-003).

These ``typing.Protocol`` contracts are what the application layer depends on; the
adapters in ``adapters/outbound`` implement them. Every signature speaks **only**
the domain dataclasses, scalars, UUIDs, and enums — never an ORM model, an
``AsyncSession``, or a parsing library. That keeps use-cases unit-testable against
in-memory fakes and lets storage/parsing be swapped without touching the core.

``@runtime_checkable`` mirrors the tracking ports so adapters can be asserted
against the Protocol in tests.

Note: ``DocumentTextExtractor.extract`` is intentionally **synchronous** — PDF/DOCX
parsing is CPU-bound and the libraries are sync; the async repositories handle I/O.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.profile.domain.models import Goals, Profile
from shared.db.enums import ProfileFormat


@runtime_checkable
class DocumentTextExtractor(Protocol):
    """Extracts plain text from uploaded document bytes for a given format."""

    def extract(self, content: bytes, fmt: ProfileFormat) -> str: ...


@runtime_checkable
class ProfileRepository(Protocol):
    """Persistence for the grounding documents (FR-01 / RW-3).

    Multiple documents (CV, cover letter, others) may be stored and active at
    once; ``add`` never deactivates anything. ``get_grounding_text`` is the single
    seam the orchestrator uses to ground the AI on **all** active documents.
    """

    async def add(self, profile: Profile) -> Profile: ...

    async def list(self) -> list[Profile]: ...

    async def get(self, document_id: UUID) -> Profile | None: ...

    async def delete(self, document_id: UUID) -> None: ...

    async def get_grounding_text(self) -> str: ...


@runtime_checkable
class GoalsRepository(Protocol):
    """Persistence for the goals singleton (FR-01)."""

    async def get(self) -> Goals | None: ...

    async def upsert(self, goals: Goals) -> Goals: ...
