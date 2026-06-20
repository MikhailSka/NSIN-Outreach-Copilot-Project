"""GetConversationDetail use case (FR-09).

Assembles the conversation read-model for ``GET /conversations/{id}``: the curated
record plus its verbatim thread (ordered by ``sent_at``) and its stage history
(ordered by ``at``). Both repository ``list_by_conversation`` methods already apply
that ordering. Raises :class:`NotFoundError` for an unknown conversation. Depends
only on the outbound ports.
"""

from uuid import UUID

from features.tracking.application.ports.outbound import (
    ConversationRepository,
    MessageRepository,
    StageEventRepository,
)
from features.tracking.domain.models import ConversationDetail
from shared.errors import NotFoundError


class GetConversationDetail:
    """Return a conversation with its full thread and stage history (FR-09)."""

    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
        stage_events: StageEventRepository,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._stage_events = stage_events

    async def execute(self, conversation_id: UUID) -> ConversationDetail:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        messages = await self._messages.list_by_conversation(conversation_id)
        stage_events = await self._stage_events.list_by_conversation(conversation_id)
        return ConversationDetail(
            conversation=conversation,
            messages=messages,
            stage_events=stage_events,
        )
