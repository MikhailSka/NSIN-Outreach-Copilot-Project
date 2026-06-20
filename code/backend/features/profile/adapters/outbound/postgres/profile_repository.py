"""Postgres adapter for :class:`ProfileRepository` (ADR-003 / RW-3).

The sole SQLAlchemy-aware layer for grounding documents: it maps the ``Profile``
ORM row ↔ the ``Profile`` domain dataclass (note the ORM column is ``format`` while
the domain field is ``fmt``). Multiple documents may be stored and active at once;
``add`` never deactivates anything. It ``flush``es (never ``commit``s) so the
caller's transaction owns commit/rollback — which is also what makes the per-test
rollback fixture work.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.profile.domain.models import Profile as ProfileDomain
from shared.db.models.profile_and_goals import Profile as ProfileRow
from shared.errors import NotFoundError


class SqlProfileRepository:
    """Implements ``features.profile.application.ports.outbound.ProfileRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ProfileRow) -> ProfileDomain:
        return ProfileDomain(
            id=row.id,
            filename=row.filename,
            fmt=row.format,
            doc_type=row.doc_type,
            raw_text=row.raw_text,
            is_active=row.is_active,
            parsed_at=row.parsed_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def add(self, profile: ProfileDomain) -> ProfileDomain:
        row = ProfileRow(
            filename=profile.filename,
            format=profile.fmt,
            doc_type=profile.doc_type,
            raw_text=profile.raw_text,
            is_active=profile.is_active,
        )
        self._session.add(row)
        # flush (not commit): assign server defaults (id/timestamps) and surface
        # integrity errors now, while leaving the transaction to the caller.
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def list(self) -> list[ProfileDomain]:
        result = await self._session.execute(
            select(ProfileRow).order_by(ProfileRow.created_at.desc())
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def get(self, document_id: UUID) -> ProfileDomain | None:
        row = await self._session.get(ProfileRow, document_id)
        return self._to_domain(row) if row is not None else None

    async def delete(self, document_id: UUID) -> None:
        row = await self._session.get(ProfileRow, document_id)
        if row is None:
            raise NotFoundError(f"Document {document_id} not found")
        await self._session.delete(row)
        await self._session.flush()

    async def get_grounding_text(self) -> str:
        """Concatenate every active document's text for AI grounding (RW-3).

        Each document is prefixed with a short ``# <doc_type>: <filename>`` header
        and the documents are separated by a blank line. Returns ``""`` when no
        active documents exist (the drafting guard still blocks as before).
        """
        result = await self._session.execute(
            select(ProfileRow)
            .where(ProfileRow.is_active.is_(True))
            .order_by(ProfileRow.created_at.desc())
        )
        parts = [
            f"# {row.doc_type.value}: {row.filename}\n{row.raw_text}"
            for row in result.scalars().all()
        ]
        return "\n\n".join(parts)
