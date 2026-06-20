"""Postgres adapter for :class:`ExtractionRepository` (ADR-003).

Maps the ``Extraction`` ORM row ↔ the ``Extraction`` domain dataclass and is the
sole SQLAlchemy-aware layer for extractions. The ``extractions`` table is 1:1 with
a conversation (UNIQUE ``conversation_id``), so ``upsert`` keys off the
conversation: it updates the existing row when one is present, otherwise inserts a
new one — mirroring the in-memory fake and the ON-CONFLICT semantics implied by
the unique constraint.

JSONB columns (``tech_stack`` / ``key_points`` / ``confidence``) round-trip as
plain Python list/dict. ``flush`` (not ``commit``) keeps the transaction with the
caller (and the test rollback fixture); ``refresh`` reads server-assigned fields
(``id`` / timestamps) back so the returned domain object is fully populated.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.extraction.domain.models import Extraction as ExtractionDomain
from shared.db.models.ai_artifacts import Extraction as ExtractionRow


class PostgresExtractionRepository:
    """Implements ``features.extraction.application.ports.outbound.ExtractionRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ExtractionRow) -> ExtractionDomain:
        return ExtractionDomain(
            id=row.id,
            conversation_id=row.conversation_id,
            source_message_id=row.source_message_id,
            hiring_company=row.hiring_company,
            recruiter_company=row.recruiter_company,
            is_via_agency=bool(row.is_via_agency),
            role_title=row.role_title,
            recruiter_name=row.recruiter_name,
            seniority=row.seniority,
            employment_type=row.employment_type,
            location=row.location,
            remote=row.remote,
            compensation=row.compensation,
            tech_stack=list(row.tech_stack or []),
            key_points=list(row.key_points or []),
            job_url=row.job_url,
            intent=row.intent,
            summary=row.summary,
            confidence=dict(row.confidence or {}),
            edited_by_user=row.edited_by_user,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _apply(row: ExtractionRow, extraction: ExtractionDomain) -> None:
        row.conversation_id = extraction.conversation_id
        row.source_message_id = extraction.source_message_id
        row.hiring_company = extraction.hiring_company
        row.recruiter_company = extraction.recruiter_company
        row.is_via_agency = extraction.is_via_agency
        row.role_title = extraction.role_title
        row.recruiter_name = extraction.recruiter_name
        row.seniority = extraction.seniority
        row.employment_type = extraction.employment_type
        row.location = extraction.location
        row.remote = extraction.remote
        row.compensation = extraction.compensation
        row.tech_stack = list(extraction.tech_stack)
        row.key_points = list(extraction.key_points)
        row.job_url = extraction.job_url
        row.intent = extraction.intent
        row.summary = extraction.summary
        row.confidence = dict(extraction.confidence)
        row.edited_by_user = extraction.edited_by_user

    async def get_by_conversation(
        self, conversation_id: UUID
    ) -> ExtractionDomain | None:
        result = await self._session.execute(
            select(ExtractionRow).where(
                ExtractionRow.conversation_id == conversation_id
            )
        )
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def upsert(self, extraction: ExtractionDomain) -> ExtractionDomain:
        # 1:1 with a conversation: update the existing row if present, else insert.
        result = await self._session.execute(
            select(ExtractionRow).where(
                ExtractionRow.conversation_id == extraction.conversation_id
            )
        )
        row = result.scalars().first()
        if row is None:
            row = ExtractionRow(conversation_id=extraction.conversation_id)
            self._apply(row, extraction)
            self._session.add(row)
        else:
            self._apply(row, extraction)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
