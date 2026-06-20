"""Postgres adapter for :class:`FlagRepository` (ADR-003).

Maps the ``Flag`` ORM row ↔ the ``Flag`` domain dataclass and is the sole
SQLAlchemy-aware layer for flags. Flags are 1:N per conversation and are
recomputed wholesale each pipeline run, so ``replace_all`` deletes the
conversation's existing rows and inserts the new batch in one transaction —
mirroring the in-memory fake. ``flush`` (not ``commit``) keeps the transaction
with the caller (and the test rollback fixture); ``refresh`` reads server-assigned
``id`` / ``created_at`` back so each returned domain object is fully populated.
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from features.fit.domain.models import Flag as FlagDomain
from shared.db.models.ai_artifacts import Flag as FlagRow


class PostgresFlagRepository:
    """Implements ``features.fit.application.ports.outbound.FlagRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: FlagRow) -> FlagDomain:
        return FlagDomain(
            id=row.id,
            conversation_id=row.conversation_id,
            type=row.type,
            verdict=row.verdict,
            target=row.target,
            message=row.message,
            severity=row.severity,
            user_note=row.user_note,
            dismissed=row.dismissed,
            created_at=row.created_at,
        )

    @staticmethod
    def _new_row(flag: FlagDomain) -> FlagRow:
        return FlagRow(
            conversation_id=flag.conversation_id,
            type=flag.type,
            verdict=flag.verdict,
            target=flag.target,
            message=flag.message,
            severity=flag.severity,
            user_note=flag.user_note,
            dismissed=flag.dismissed,
        )

    async def list_by_conversation(self, conversation_id: UUID) -> list[FlagDomain]:
        result = await self._session.execute(
            select(FlagRow)
            .where(FlagRow.conversation_id == conversation_id)
            .order_by(FlagRow.created_at)
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def replace_all(
        self, conversation_id: UUID, flags: list[FlagDomain]
    ) -> list[FlagDomain]:
        # Recomputed wholesale: drop the conversation's existing flags first.
        await self._session.execute(
            delete(FlagRow).where(FlagRow.conversation_id == conversation_id)
        )
        rows = [self._new_row(flag) for flag in flags]
        self._session.add_all(rows)
        await self._session.flush()
        persisted: list[FlagDomain] = []
        for row in rows:
            await self._session.refresh(row)
            persisted.append(self._to_domain(row))
        return persisted

    async def add(self, flag: FlagDomain) -> FlagDomain:
        # Single insert, leaving the conversation's other flags intact (FR-11).
        row = self._new_row(flag)
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def get(self, flag_id: UUID) -> FlagDomain | None:
        result = await self._session.execute(
            select(FlagRow).where(FlagRow.id == flag_id)
        )
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def update(self, flag: FlagDomain) -> FlagDomain:
        result = await self._session.execute(
            select(FlagRow).where(FlagRow.id == flag.id)
        )
        row = result.scalars().first()
        if row is None:
            raise ValueError(f"Flag {flag.id} not found.")
        row.type = flag.type
        row.verdict = flag.verdict
        row.target = flag.target
        row.message = flag.message
        row.severity = flag.severity
        row.user_note = flag.user_note
        row.dismissed = flag.dismissed
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
