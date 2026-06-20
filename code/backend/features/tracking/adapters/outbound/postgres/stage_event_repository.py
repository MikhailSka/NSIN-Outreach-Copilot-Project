"""Postgres adapter for :class:`StageEventRepository` (ADR-003).

Maps the append-only ``StageEvent`` ORM row ↔ its domain dataclass. ``id`` is a
BIGINT identity and ``at`` defaults to ``now()`` server-side, so both are read
back after ``flush`` + ``refresh``. ``list_by_conversation`` orders by ``at`` (the
funnel timeline, FR-13). Append-only: no update/delete here by design.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import StageEvent as StageEventDomain
from shared.db.models.history import StageEvent as StageEventRow


class PostgresStageEventRepository:
    """Implements ``...ports.outbound.StageEventRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: StageEventRow) -> StageEventDomain:
        return StageEventDomain(
            id=row.id,
            conversation_id=row.conversation_id,
            from_stage=row.from_stage,
            to_stage=row.to_stage,
            at=row.at,
        )

    async def add(self, event: StageEventDomain) -> StageEventDomain:
        row = StageEventRow(
            conversation_id=event.conversation_id,
            from_stage=event.from_stage,
            to_stage=event.to_stage,
        )
        # 'at' defaults to now() server-side; honour an explicit value when given.
        if event.at is not None:
            row.at = event.at
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def list_by_conversation(
        self, conversation_id: UUID
    ) -> list[StageEventDomain]:
        result = await self._session.execute(
            select(StageEventRow)
            .where(StageEventRow.conversation_id == conversation_id)
            .order_by(StageEventRow.at)
        )
        return [self._to_domain(row) for row in result.scalars().all()]
