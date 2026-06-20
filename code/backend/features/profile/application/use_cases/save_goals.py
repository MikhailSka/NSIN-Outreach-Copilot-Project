"""SaveGoals use case (FR-01).

Upserts the owner's goals singleton. Empty ``target_roles`` is allowed (FR-01
warns, never rejects). Reads any existing record so the same row is updated
(its id preserved) rather than duplicated. Depends only on the outbound port.
"""

from features.profile.application.ports.outbound import GoalsRepository
from features.profile.domain.models import Goals


class SaveGoals:
    """Create or update the single goals record (FR-01)."""

    def __init__(self, goals: GoalsRepository) -> None:
        self._goals = goals

    async def execute(
        self,
        *,
        target_roles: list[str],
        avoid_roles: list[str],
        priorities: list[str],
        deal_breakers: list[str],
        allow_strategic_exceptions: bool,
        notes: str | None,
    ) -> Goals:
        existing = await self._goals.get()
        goals = Goals(
            target_roles=target_roles,
            avoid_roles=avoid_roles,
            priorities=priorities,
            deal_breakers=deal_breakers,
            allow_strategic_exceptions=allow_strategic_exceptions,
            notes=notes,
            id=existing.id if existing is not None else None,
        )
        return await self._goals.upsert(goals)
