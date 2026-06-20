"""ChangeStage use case (FR-10).

Moves a conversation to a new stage: it validates the close rule (closing needs an
outcome), writes an append-only ``stage_event`` recording the transition, and
updates the conversation's current ``stage`` (and ``outcome`` when closing). Raises
:class:`NotFoundError` for an unknown conversation. The guard runs *before* any
write, so a rejected close leaves no stage_event behind.

Transitions are unconstrained (any → any) in v1 by design (FR-10); only the close
rule is enforced. Depends only on the outbound ports — unit-tested with fakes.
"""

from dataclasses import replace
from uuid import UUID

from features.tracking.application.ports.outbound import (
    ConversationRepository,
    StageEventRepository,
)
from features.tracking.domain.models import Conversation, StageEvent
from features.tracking.domain.rules import ensure_outcome_for_close
from shared.db.enums import ConversationOutcome, ConversationStage
from shared.errors import NotFoundError


class ChangeStage:
    """Transition a conversation to a new stage and record it in the history."""

    def __init__(
        self,
        conversations: ConversationRepository,
        stage_events: StageEventRepository,
    ) -> None:
        self._conversations = conversations
        self._stage_events = stage_events

    async def execute(
        self,
        *,
        conversation_id: UUID,
        to_stage: ConversationStage,
        outcome: ConversationOutcome | None = None,
    ) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        # Enforce the close rule before writing anything (FR-10): a rejected close
        # must not leave a dangling stage_event.
        ensure_outcome_for_close(to_stage, outcome)

        await self._stage_events.add(
            StageEvent(
                conversation_id=conversation_id,
                from_stage=conversation.stage,
                to_stage=to_stage,
            )
        )

        updated = replace(
            conversation,
            stage=to_stage,
            outcome=outcome if to_stage is ConversationStage.closed else conversation.outcome,
        )
        return await self._conversations.update(updated)
