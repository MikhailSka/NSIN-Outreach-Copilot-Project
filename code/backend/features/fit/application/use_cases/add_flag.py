"""AddManualFlag use case (RW-1, user-added flags).

Builds an advisory :class:`Flag` from the user's input and persists it via
``FlagRepository.add`` — a SINGLE insert that leaves the conversation's other
flags intact. This is deliberately *not* the wholesale ``replace_all`` the pipeline
uses on each recompute: a manually added flag must sit alongside the pipeline's
flags, not wipe them. FR-08 flags are advisory only, so this never rejects or
filters a conversation.

Depends only on the ``FlagRepository`` port (no SQLAlchemy, no FastAPI), so it is
unit-tested against the in-memory fake.
"""

from uuid import UUID

from features.fit.application.ports.outbound import FlagRepository
from features.fit.domain.models import Flag
from shared.db.enums import FlagSeverity, FlagType, FlagVerdict


class AddManualFlag:
    """Append a single user-authored advisory flag to a conversation (FR-08)."""

    def __init__(self, flags: FlagRepository) -> None:
        self._flags = flags

    async def execute(
        self,
        *,
        conversation_id: UUID,
        type: FlagType,
        target: str,
        message: str,
        severity: FlagSeverity = FlagSeverity.info,
        verdict: FlagVerdict | None = None,
    ) -> Flag:
        return await self._flags.add(
            Flag(
                conversation_id=conversation_id,
                type=type,
                target=target,
                message=message,
                severity=severity,
                verdict=verdict,
                dismissed=False,
            )
        )
