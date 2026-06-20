"""Outbound ports for the research feature (hexagonal boundary, ADR-003).

These ``typing.Protocol`` definitions are the contracts the application layer
depends on. The ``httpx`` web adapter and the Postgres repository in
``adapters/outbound`` implement them, and the in-memory fakes in ``tests/fakes``
implement them for unit tests. Every signature speaks **only** the domain
``WebSource`` / ``Brief``, scalars and UUIDs — never an ORM model, an
``AsyncSession``, or an ``httpx.Response``.

``@runtime_checkable`` mirrors ``shared/llm/port.py`` and the other feature ports
so adapters can be asserted against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.research.domain.models import Brief, WebSource


@runtime_checkable
class WebResearchPort(Protocol):
    """Free web research (FR-06): a search + a single-page fetch.

    Implementations must be resilient — returning ``[]`` / ``None`` rather than
    raising is preferred — but ``BuildBrief`` also guards every call, so an
    adapter that does raise on a transient error never breaks the pipeline.
    """

    async def search(self, query: str) -> list[WebSource]:
        """Return the top web hits for ``query`` (company name), newest-first-ish."""
        ...

    async def fetch(self, url: str) -> str | None:
        """Return the visible text of ``url``, or ``None`` if it is unreachable."""
        ...


@runtime_checkable
class ResearchBriefRepository(Protocol):
    """Persistence for the 1:1 conversation research brief (FR-06)."""

    async def get_by_conversation(self, conversation_id: UUID) -> Brief | None: ...

    async def upsert(self, brief: Brief) -> Brief: ...
