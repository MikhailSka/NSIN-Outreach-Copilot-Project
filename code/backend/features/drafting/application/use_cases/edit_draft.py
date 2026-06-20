"""EditDraft use case (FR-15 draft edit).

Records the user's inline revision of the conversation's current reply draft. The
edit is stored in ``edited_body`` with ``edited_by_user=True`` — the original
generated ``body`` is left untouched so the AI's version is never lost (FR-15:
"editing the draft does not lose the original generated version"). The current
draft is updated in place (no new draft row, no demotion); a missing current draft
raises :class:`NotFoundError` (→ 404 at the HTTP boundary).

Depends only on the ``DraftRepository`` port (no SQLAlchemy, no FastAPI), so it is
unit-tested against the in-memory repository.
"""

from dataclasses import replace
from uuid import UUID

from features.drafting.application.ports.outbound import DraftRepository
from features.drafting.domain.models import Draft
from shared.errors import NotFoundError


class EditDraft:
    """Store a user's inline edit of the current draft (FR-15)."""

    def __init__(self, drafts: DraftRepository) -> None:
        self._drafts = drafts

    async def execute(self, *, conversation_id: UUID, edited_body: str) -> Draft:
        current = await self._drafts.get_current(conversation_id)
        if current is None:
            raise NotFoundError(
                f"No draft exists for conversation {conversation_id}"
            )
        # Keep the original generated ``body``; record the revision separately so
        # the AI version remains available for reference (FR-15).
        edited = replace(current, edited_body=edited_body, edited_by_user=True)
        return await self._drafts.update(edited)
