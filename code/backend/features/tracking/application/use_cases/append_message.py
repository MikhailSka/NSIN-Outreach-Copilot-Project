"""AppendMessage use case (FR-09).

Appends a message **verbatim** to an existing conversation's thread and recomputes
the ``needs_response`` flag from the full thread (an outbound reply clears it; a
later inbound re-raises it). Raises :class:`NotFoundError` for an unknown
conversation. Depends only on the outbound ports — unit-tested with fakes.
"""

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from features.tracking.application.ports.outbound import (
    ConversationRepository,
    MessageRepository,
)
from features.tracking.domain.models import Message
from features.tracking.domain.rules import compute_needs_response
from shared.db.enums import Channel, Direction, MessageSource
from shared.errors import NotFoundError


class AppendMessage:
    """Append a verbatim message to a conversation and refresh ``needs_response``."""

    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
    ) -> None:
        self._conversations = conversations
        self._messages = messages

    async def execute(
        self,
        *,
        conversation_id: UUID,
        body: str,
        direction: Direction,
        channel: Channel,
        source: MessageSource,
        sent_at: datetime,
        external_id: str | None = None,
    ) -> Message:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        message = await self._messages.add(
            Message(
                conversation_id=conversation_id,
                direction=direction,
                channel=channel,
                body=body,
                source=source,
                sent_at=sent_at,
                external_id=external_id,
            )
        )

        thread = await self._messages.list_by_conversation(conversation_id)
        needs_response = compute_needs_response(thread)
        await self._conversations.update(
            replace(conversation, needs_response=needs_response)
        )

        return message
