"""CreateConversation use case (FR-09/FR-10).

Opens a new pipeline record from a first message. It resolves the contact
(reusing an existing one when the email matches — FR-11's strong key — otherwise
creating it), stores the first message **verbatim**, writes the creation
stage-event (``None → new``), and derives ``needs_response`` from the thread.

Depends only on the outbound ports (no SQLAlchemy, no FastAPI), so it is unit-
tested against the in-memory fakes.
"""

from dataclasses import replace
from datetime import datetime

from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
    MessageRepository,
    StageEventRepository,
)
from features.tracking.domain.models import (
    Contact,
    Conversation,
    Message,
    StageEvent,
)
from features.tracking.domain.rules import compute_needs_response
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)


class CreateConversation:
    """Create a conversation, store its first message, and seed its stage history."""

    def __init__(
        self,
        contacts: ContactRepository,
        conversations: ConversationRepository,
        messages: MessageRepository,
        stage_events: StageEventRepository,
    ) -> None:
        self._contacts = contacts
        self._conversations = conversations
        self._messages = messages
        self._stage_events = stage_events

    async def _resolve_contact_id(self, contact: Contact) -> "Contact":
        """Reuse an existing contact when the email matches; otherwise persist a
        new one. A contact with no email always creates a new record (NULLs are
        distinct, FR-11)."""
        if contact.email is not None:
            existing = await self._contacts.get_by_email(contact.email)
            if existing is not None:
                return existing
        return await self._contacts.add(contact)

    async def execute(
        self,
        *,
        contact: Contact,
        channel: Channel,
        body: str,
        sent_at: datetime,
        source: MessageSource,
        direction: Direction = Direction.inbound,
        hiring_company: str | None = None,
        role_title: str | None = None,
        external_id: str | None = None,
    ) -> Conversation:
        resolved = await self._resolve_contact_id(contact)
        assert resolved.id is not None  # set by the repository on persist

        conversation = await self._conversations.add(
            Conversation(
                contact_id=resolved.id,
                hiring_company=hiring_company,
                role_title=role_title,
                channel=channel,
                direction=direction,
                status=ConversationStatus.open,
                stage=ConversationStage.new,
            )
        )
        assert conversation.id is not None  # set by the repository on persist

        message = await self._messages.add(
            Message(
                conversation_id=conversation.id,
                direction=direction,
                channel=channel,
                body=body,
                source=source,
                sent_at=sent_at,
                external_id=external_id,
            )
        )

        await self._stage_events.add(
            StageEvent(
                conversation_id=conversation.id,
                from_stage=None,
                to_stage=ConversationStage.new,
            )
        )

        needs_response = compute_needs_response([message])
        return await self._conversations.update(
            replace(conversation, needs_response=needs_response)
        )
