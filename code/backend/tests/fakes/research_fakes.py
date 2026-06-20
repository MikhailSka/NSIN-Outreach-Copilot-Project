"""In-memory fakes for the research feature's outbound ports (FR-06).

Used by unit tests. Implements:
- ``WebResearchPort``  — controllable fake for search + fetch.
- ``InMemoryResearchBriefRepository`` — implements ``ResearchBriefRepository``
  without I/O.

All fakes mirror the conventions established in ``extraction_fakes.py``.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

# These modules are the target of the RED phase — they do not exist yet.
# The tests that import this fake will fail with ImportError (RED) until the
# implementer creates the production files.
from features.research.domain.models import Brief, WebSource
from features.research.application.ports.outbound import (  # noqa: F401
    ResearchBriefRepository,
    WebResearchPort,
)


class FakeWebResearch:
    """Implements ``WebResearchPort``.

    Keyword-args control behaviour:
    - ``search_results`` — returned by ``search()`` on every call.
    - ``pages`` — maps url → page text returned by ``fetch(url)``.
    - ``fail_search`` — if True, ``search()`` raises ``RuntimeError``.
    - ``fail_fetch`` — if True, ``fetch()`` raises ``RuntimeError``.

    ``search_calls`` and ``fetch_calls`` record every call for assertions.
    """

    def __init__(
        self,
        search_results: list[WebSource] | None = None,
        pages: dict[str, str] | None = None,
        *,
        fail_search: bool = False,
        fail_fetch: bool = False,
    ) -> None:
        self._search_results: list[WebSource] = search_results or []
        self._pages: dict[str, str] = pages or {}
        self._fail_search = fail_search
        self._fail_fetch = fail_fetch
        self.search_calls: list[str] = []
        self.fetch_calls: list[str] = []

    async def search(self, query: str) -> list[WebSource]:
        self.search_calls.append(query)
        if self._fail_search:
            raise RuntimeError(f"FakeWebResearch: forced search failure for query={query!r}")
        return list(self._search_results)

    async def fetch(self, url: str) -> str | None:
        self.fetch_calls.append(url)
        if self._fail_fetch:
            raise RuntimeError(f"FakeWebResearch: forced fetch failure for url={url!r}")
        return self._pages.get(url)


class InMemoryResearchBriefRepository:
    """Implements ``ResearchBriefRepository`` Protocol (async).

    ``upsert`` creates a new record when none exists for the conversation, or
    replaces the existing one (mirroring the UNIQUE conversation_id constraint).
    ``id`` and ``generated_at`` are assigned on first insert.
    """

    def __init__(self) -> None:
        self._records: dict[UUID, Brief] = {}

    async def get_by_conversation(self, conversation_id: UUID) -> Brief | None:
        return self._records.get(conversation_id)

    async def upsert(self, brief: Brief) -> Brief:
        now = datetime.now(UTC)
        if brief.id is None:
            persisted = replace(
                brief,
                id=uuid4(),
                generated_at=now,
            )
        else:
            persisted = replace(brief, generated_at=now)
        self._records[persisted.conversation_id] = persisted
        return persisted

    # ------------------------------------------------------------------
    # Convenience helpers for assertions.
    # ------------------------------------------------------------------

    def all_briefs(self) -> list[Brief]:
        return list(self._records.values())

    def count(self) -> int:
        return len(self._records)
