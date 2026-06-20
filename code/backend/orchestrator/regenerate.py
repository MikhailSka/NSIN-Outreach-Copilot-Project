"""RegenerateDraftFlow — re-draft one conversation in a new tone (FR-07 regenerate).

This is the coordination seam (ADR-003) behind the FR-15 draft-review UI's
"regenerate" / tone controls. It assembles the same grounding the per-message
pipeline uses — all active grounding documents (RW-3), the stored extraction
(FR-05) and the stored research brief (FR-06) — into a :class:`DraftContext`,
then delegates to the real
:class:`~features.drafting.application.use_cases.generate_draft.GenerateDraft`
use-case, which demotes the prior current draft and adds the new one (1:N history,
exactly one ``is_current=True``).

Like the pipeline, this module MAY depend on several features at once; the features
never import each other. Unlike the pipeline it does NOT swallow failures — a
regenerate is a direct, user-initiated request, so when there are no grounding
documents ``GenerateDraft`` raises :class:`~shared.errors.ValidationError` and we
let it propagate (the HTTP boundary maps it to 422).
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from orchestrator.draft_context import build_draft_context
from shared.db.enums import DraftTone

if TYPE_CHECKING:
    from features.drafting.application.use_cases.generate_draft import GenerateDraft
    from features.drafting.domain.models import Draft
    from features.extraction.application.ports.outbound import ExtractionRepository
    from features.profile.application.ports.outbound import ProfileRepository
    from features.research.application.ports.outbound import ResearchBriefRepository
    from features.tracking.application.ports.outbound import (
        ConversationRepository,
        MessageRepository,
    )


class RegenerateDraftFlow:
    """Re-draft a conversation's reply in a requested tone (FR-07 regenerate)."""

    def __init__(
        self,
        profiles: ProfileRepository,
        extractions: ExtractionRepository,
        briefs: ResearchBriefRepository,
        conversations: ConversationRepository,
        messages: MessageRepository,
        generate_draft: GenerateDraft,
    ) -> None:
        self._profiles = profiles
        self._extractions = extractions
        self._briefs = briefs
        self._conversations = conversations
        self._messages = messages
        self._generate_draft = generate_draft

    async def execute(
        self,
        *,
        conversation_id: UUID,
        tone: DraftTone,
        length_target: int = 150,
    ) -> Draft:
        profile_text = await self._profiles.get_grounding_text()
        extraction = await self._extractions.get_by_conversation(conversation_id)
        brief = await self._briefs.get_by_conversation(conversation_id)
        conversation = await self._conversations.get(conversation_id)
        messages = await self._messages.list_by_conversation(conversation_id)

        # Stage-aware grounding (FR-07/FR-10): the recruiter name + position detail from
        # the extraction, the current stage + verbatim thread from the conversation — so
        # a regenerate on a mid-thread/interview conversation writes a confirmation
        # addressed by name, not a generic first-contact pitch.
        context = build_draft_context(
            extraction=extraction,
            brief=brief,
            stage=conversation.stage if conversation else None,
            messages=messages,
        )

        # GenerateDraft guards the no-document case: it raises ValidationError
        # (→ 422) before calling the LLM or persisting anything. ``get_grounding_text``
        # returns "" when there are no active documents (RW-3), so that guard fires.
        return await self._generate_draft.execute(
            conversation_id=conversation_id,
            profile_text=profile_text,
            context=context,
            tone=tone,
            length_target=length_target,
        )
