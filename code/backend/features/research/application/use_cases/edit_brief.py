"""EditBrief use case (FR-06 editable research brief, SET-1).

Applies a user's manual correction to an existing research brief. Only the
fields the caller passes are changed; every other field — including the cited
``sources`` and server-managed timestamps — is preserved (a true partial update
via :func:`dataclasses.replace` on the frozen domain object). This lets the user
fix the AI's company summary, size, news, requirements, responsibilities, or
relevance notes without losing the rest of the brief.

Raises :class:`NotFoundError` when no brief exists for the conversation (the HTTP
layer maps that to 404). Depends only on the ``ResearchBriefRepository`` port, so
it is unit-tested against the in-memory fake.
"""

from dataclasses import replace
from typing import Any
from uuid import UUID

from features.research.application.ports.outbound import ResearchBriefRepository
from features.research.domain.models import Brief
from shared.errors import NotFoundError, ValidationError

# Fields a user may correct (FR-06). Identity, the real researched company,
# cited sources, the position source URL, AI fit_flags, and server timestamps are
# excluded so an edit can never overwrite provenance or server-managed state.
_EDITABLE_FIELDS = frozenset(
    {
        "company_summary",
        "company_size",
        "news",
        "position_requirements",
        "position_responsibilities",
        "relevance_notes",
    }
)


class EditBrief:
    """Persist a partial, user-driven edit to a conversation's research brief."""

    def __init__(self, briefs: ResearchBriefRepository) -> None:
        self._briefs = briefs

    async def execute(
        self,
        *,
        conversation_id: UUID,
        **fields: Any,
    ) -> Brief:
        unknown = set(fields) - _EDITABLE_FIELDS
        if unknown:
            raise ValidationError(
                f"Cannot edit non-editable brief fields: {sorted(unknown)}"
            )

        existing = await self._briefs.get_by_conversation(conversation_id)
        if existing is None:
            raise NotFoundError(
                f"No research brief exists for conversation {conversation_id}"
            )

        # Replace only the provided field keys; everything else is preserved.
        updated = replace(existing, **fields)
        return await self._briefs.upsert(updated)
