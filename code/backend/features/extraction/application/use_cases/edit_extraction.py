"""EditExtraction use case (FR-05).

Applies a user's manual correction to an existing extraction. A user edit
overrides the AI value and sets ``edited_by_user = True`` (which later guards
``ExtractOpportunity`` from clobbering it on re-extraction). Only the fields the
caller passes are changed; every other field is preserved — a true partial
update via :func:`dataclasses.replace` on the frozen domain object.

Raises :class:`NotFoundError` when no extraction exists for the conversation
(the HTTP layer maps that to 404). Depends only on the ``ExtractionRepository``
port, so it is unit-tested against the in-memory fake.
"""

from dataclasses import replace
from typing import Any
from uuid import UUID

from features.extraction.application.ports.outbound import ExtractionRepository
from features.extraction.domain.models import Extraction
from shared.errors import NotFoundError, ValidationError

# Fields a user may correct (FR-05). Identity, server-managed timestamps, and the
# edit flag itself are excluded so a caller can never overwrite them or silently
# undo the re-extraction guard.
_EDITABLE_FIELDS = frozenset(
    {
        "hiring_company",
        "recruiter_company",
        "is_via_agency",
        "role_title",
        "recruiter_name",
        "seniority",
        "employment_type",
        "location",
        "remote",
        "compensation",
        "tech_stack",
        "key_points",
        "job_url",
        "intent",
        "summary",
        "confidence",
    }
)


class EditExtraction:
    """Persist a partial, user-driven edit to a conversation's extraction (FR-05)."""

    def __init__(self, extractions: ExtractionRepository) -> None:
        self._extractions = extractions

    async def execute(
        self,
        *,
        conversation_id: UUID,
        **fields: Any,
    ) -> Extraction:
        unknown = set(fields) - _EDITABLE_FIELDS
        if unknown:
            raise ValidationError(f"Cannot edit non-editable fields: {sorted(unknown)}")

        existing = await self._extractions.get_by_conversation(conversation_id)
        if existing is None:
            raise NotFoundError(
                f"No extraction exists for conversation {conversation_id}"
            )

        # Replace only the provided field keys; mark as user-edited so a later
        # re-extraction (force=False) preserves these corrections.
        updated = replace(existing, **fields, edited_by_user=True)
        return await self._extractions.upsert(updated)
