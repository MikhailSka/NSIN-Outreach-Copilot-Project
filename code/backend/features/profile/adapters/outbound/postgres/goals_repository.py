"""Postgres adapter for :class:`GoalsRepository` (ADR-003).

Maps the ``Goal`` ORM row ↔ the ``Goals`` domain dataclass and treats goals as a
singleton: ``get`` returns the first row (or ``None``); ``upsert`` updates the
existing row when the domain object carries an id, otherwise inserts a new one.
Nullable JSONB list columns are normalised to ``list[str]`` (``None`` → ``[]``).
``flush`` (not ``commit``) keeps the transaction with the caller / test fixture.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.profile.domain.models import Goals as GoalsDomain
from shared.db.models.profile_and_goals import Goal as GoalRow


class SqlGoalsRepository:
    """Implements ``features.profile.application.ports.outbound.GoalsRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: GoalRow) -> GoalsDomain:
        return GoalsDomain(
            id=row.id,
            target_roles=list(row.target_roles or []),
            avoid_roles=list(row.avoid_roles or []),
            priorities=list(row.priorities or []),
            deal_breakers=list(row.deal_breakers or []),
            allow_strategic_exceptions=row.allow_strategic_exceptions,
            notes=row.notes,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _apply(row: GoalRow, goals: GoalsDomain) -> None:
        row.target_roles = list(goals.target_roles)
        row.avoid_roles = list(goals.avoid_roles)
        row.priorities = list(goals.priorities)
        row.deal_breakers = list(goals.deal_breakers)
        row.allow_strategic_exceptions = goals.allow_strategic_exceptions
        row.notes = goals.notes

    async def get(self) -> GoalsDomain | None:
        result = await self._session.execute(select(GoalRow))
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def upsert(self, goals: GoalsDomain) -> GoalsDomain:
        row: GoalRow | None = None
        if goals.id is not None:
            row = await self._session.get(GoalRow, goals.id)
        if row is None:
            row = GoalRow(target_roles=list(goals.target_roles))
            self._apply(row, goals)
            self._session.add(row)
        else:
            self._apply(row, goals)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
