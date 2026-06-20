"""Postgres adapter for :class:`ResearchBriefRepository` (ADR-003).

Maps the ``ResearchBrief`` ORM row ↔ the ``Brief`` domain dataclass and is the
sole SQLAlchemy-aware layer for research briefs. The ``research_briefs`` table is
1:1 with a conversation (UNIQUE ``conversation_id``), so ``upsert`` keys off the
conversation: it updates the existing row when one is present, otherwise inserts a
new one — mirroring the in-memory fake and the ON-CONFLICT semantics implied by
the unique constraint.

JSONB columns round-trip as plain Python ``list``/``dict``. ``sources`` is the
one structured column: the domain holds ``Source(title, url)`` value objects,
persisted as ``[{"title", "url"}]`` and rebuilt on read. ``flush`` (not
``commit``) keeps the transaction with the caller (and the test rollback
fixture); ``refresh`` reads server-assigned ``id`` / ``generated_at`` back so the
returned domain object is fully populated.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.research.domain.models import Brief, Source
from shared.db.models.ai_artifacts import ResearchBrief as ResearchBriefRow


class PostgresResearchBriefRepository:
    """Implements ``features.research.application.ports.outbound.ResearchBriefRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _sources_to_jsonb(sources: list[Source]) -> list[dict[str, str]]:
        return [{"title": s.title, "url": s.url} for s in sources]

    @staticmethod
    def _sources_from_jsonb(raw: Any) -> list[Source]:
        return [
            Source(title=item.get("title", ""), url=item.get("url", ""))
            for item in (raw or [])
        ]

    @classmethod
    def _to_domain(cls, row: ResearchBriefRow) -> Brief:
        return Brief(
            id=row.id,
            conversation_id=row.conversation_id,
            researched_company=row.researched_company,
            company_summary=row.company_summary,
            company_size=row.company_size,
            news=list(row.news or []),
            sources=cls._sources_from_jsonb(row.sources),
            position_source_url=row.position_source_url,
            position_requirements=list(row.position_requirements or []),
            position_responsibilities=list(row.position_responsibilities or []),
            relevance_notes=row.relevance_notes,
            fit_flags=list(row.fit_flags or []),
            generated_at=row.generated_at,
        )

    @classmethod
    def _apply(cls, row: ResearchBriefRow, brief: Brief) -> None:
        row.conversation_id = brief.conversation_id
        row.researched_company = brief.researched_company
        row.company_summary = brief.company_summary
        row.company_size = brief.company_size
        row.news = list(brief.news)
        row.sources = cls._sources_to_jsonb(brief.sources)
        row.position_source_url = brief.position_source_url
        row.position_requirements = list(brief.position_requirements)
        row.position_responsibilities = list(brief.position_responsibilities)
        row.relevance_notes = brief.relevance_notes
        row.fit_flags = list(brief.fit_flags)

    async def get_by_conversation(self, conversation_id: UUID) -> Brief | None:
        result = await self._session.execute(
            select(ResearchBriefRow).where(
                ResearchBriefRow.conversation_id == conversation_id
            )
        )
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def upsert(self, brief: Brief) -> Brief:
        # 1:1 with a conversation: update the existing row if present, else insert.
        result = await self._session.execute(
            select(ResearchBriefRow).where(
                ResearchBriefRow.conversation_id == brief.conversation_id
            )
        )
        row = result.scalars().first()
        if row is None:
            row = ResearchBriefRow(conversation_id=brief.conversation_id)
            self._apply(row, brief)
            self._session.add(row)
        else:
            self._apply(row, brief)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
