"""ComputeFlags use case (FR-08).

Recomputes the full advisory flag set for a conversation from a
:class:`FitContext` and persists it, **replacing** any flags from a previous run
(no accumulation). The decision logic lives entirely in the pure
:func:`features.fit.domain.rules.build_flags`; this use-case only orchestrates
build → persist. Depends only on the ``FlagRepository`` port, so it is unit
tested against the in-memory fake.
"""

from uuid import UUID

from features.fit.application.ports.outbound import FlagRepository
from features.fit.domain.models import FitContext, Flag
from features.fit.domain.rules import build_flags


class ComputeFlags:
    """Build the advisory flags for a conversation and replace the stored set (FR-08)."""

    def __init__(self, flags: FlagRepository) -> None:
        self._flags = flags

    async def execute(
        self,
        *,
        conversation_id: UUID,
        context: FitContext,
    ) -> list[Flag]:
        return await self._flags.replace_all(
            conversation_id, build_flags(conversation_id, context)
        )
