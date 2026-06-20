"""Postgres adapter for :class:`ContactRepository` (ADR-003).

This is the **only** layer that touches SQLAlchemy for contacts: it queries the
``Contact`` ORM model and maps rows ↔ the ``Contact`` domain dataclass. It
``flush``es (never ``commit``s) so the caller's transaction owns commit/rollback —
which is also what makes the per-test ``db_session`` rollback fixture work.
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import Contact as ContactDomain
from shared.db.models.pipeline import Contact as ContactRow


class PostgresContactRepository:
    """Implements ``features.tracking.application.ports.outbound.ContactRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ContactRow) -> ContactDomain:
        return ContactDomain(
            id=row.id,
            name=row.name,
            recruiter_company=row.recruiter_company,
            email=row.email,
            linkedin_url=row.linkedin_url,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def add(self, contact: ContactDomain) -> ContactDomain:
        row = ContactRow(
            name=contact.name,
            recruiter_company=contact.recruiter_company,
            email=contact.email,
            linkedin_url=contact.linkedin_url,
        )
        self._session.add(row)
        # flush (not commit): assign server defaults (id/timestamps) and surface
        # integrity errors now, while leaving the transaction to the caller.
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def get(self, contact_id: UUID) -> ContactDomain | None:
        row = await self._session.get(ContactRow, contact_id)
        return self._to_domain(row) if row is not None else None

    async def get_by_email(self, email: str) -> ContactDomain | None:
        result = await self._session.execute(
            select(ContactRow).where(ContactRow.email == email)
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row is not None else None

    async def list_all(self) -> list[ContactDomain]:
        result = await self._session.execute(select(ContactRow))
        return [self._to_domain(row) for row in result.scalars().all()]

    async def update(self, contact: ContactDomain) -> ContactDomain:
        if contact.id is None:
            raise ValueError("Cannot update a Contact without an id.")
        row = await self._session.get(ContactRow, contact.id)
        if row is None:
            raise ValueError(f"Contact {contact.id} does not exist.")
        row.name = contact.name
        row.recruiter_company = contact.recruiter_company
        row.email = contact.email
        row.linkedin_url = contact.linkedin_url
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def delete_all(self) -> int:
        """Delete every contact (FR-18 reset-history). Must run AFTER conversations
        are gone — ``conversations.contact_id`` has no cascade, so deleting a
        referenced contact first would violate the FK. Single bulk DELETE; returns
        the number removed."""
        result = await self._session.execute(delete(ContactRow))
        await self._session.flush()
        return result.rowcount or 0
