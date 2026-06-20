"""Unit tests for AppendMessage use case (FR-09).

Tests cover:
- Appending an outbound reply to an inbound-initiated conversation flips
  needs_response to False.
- Appending a later inbound message flips needs_response back to True.
- NotFoundError is raised for an unknown conversation_id.
- The returned object is a Message domain object with the correct fields.
- The appended message is linked to the conversation.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact, Conversation, Message
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)
from shared.errors import NotFoundError
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BASE_TIME = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


def _make_repos() -> tuple[
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
]:
    return (
        InMemoryContactRepository(),
        InMemoryConversationRepository(),
        InMemoryMessageRepository(),
        InMemoryStageEventRepository(),
    )


async def _seed_conversation(
    contacts: InMemoryContactRepository,
    conversations: InMemoryConversationRepository,
    messages: InMemoryMessageRepository,
    stage_events: InMemoryStageEventRepository,
    *,
    first_direction: Direction = Direction.inbound,
) -> Conversation:
    """Use CreateConversation to seed a conversation with one message."""
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    contact = Contact(name="Recruiter", email="r@example.com")
    return await uc.execute(
        contact=contact,
        channel=Channel.email,
        body="Initial message",
        sent_at=_BASE_TIME,
        source=MessageSource.paste,
        direction=first_direction,
    )


# ---------------------------------------------------------------------------
# Happy path — append returns a Message
# ---------------------------------------------------------------------------


class TestAppendMessageHappyPath:
    async def test_returns_message_domain_object(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = AppendMessage(conversations=conversations, messages=messages)

        result = await uc.execute(
            conversation_id=conv.id,
            body="Reply body",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )
        assert isinstance(result, Message)

    async def test_returned_message_has_server_assigned_id(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = AppendMessage(conversations=conversations, messages=messages)

        result = await uc.execute(
            conversation_id=conv.id,
            body="Any body",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )
        assert result.id is not None

    async def test_returned_message_linked_to_conversation(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = AppendMessage(conversations=conversations, messages=messages)

        result = await uc.execute(
            conversation_id=conv.id,
            body="linked",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )
        assert result.conversation_id == conv.id

    async def test_returned_message_body_verbatim(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = AppendMessage(conversations=conversations, messages=messages)
        body = "Verbatim\tbody\nwith\n\nnewlines"

        result = await uc.execute(
            conversation_id=conv.id,
            body=body,
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )
        assert result.body == body

    async def test_external_id_stored_when_given(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = AppendMessage(conversations=conversations, messages=messages)

        result = await uc.execute(
            conversation_id=conv.id,
            body="body",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
            external_id="ext-reply-001",
        )
        assert result.external_id == "ext-reply-001"


# ---------------------------------------------------------------------------
# needs_response recomputation
# ---------------------------------------------------------------------------


class TestAppendMessageNeedsResponse:
    async def test_outbound_reply_flips_needs_response_to_false(self) -> None:
        """Inbound first message → needs_response=True; outbound reply → False."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(
            contacts, conversations, messages, stage_events,
            first_direction=Direction.inbound,
        )
        # Confirm initial state.
        fresh = await conversations.get(conv.id)
        assert fresh is not None
        assert fresh.needs_response is True

        uc = AppendMessage(conversations=conversations, messages=messages)
        await uc.execute(
            conversation_id=conv.id,
            body="Our outbound reply",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )

        updated = await conversations.get(conv.id)
        assert updated is not None
        assert updated.needs_response is False

    async def test_later_inbound_flips_needs_response_back_to_true(self) -> None:
        """After an outbound reply (needs_response=False), a new inbound → True."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(
            contacts, conversations, messages, stage_events,
            first_direction=Direction.inbound,
        )
        uc = AppendMessage(conversations=conversations, messages=messages)

        # Outbound reply.
        await uc.execute(
            conversation_id=conv.id,
            body="Our reply",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )

        # Recruiter sends a follow-up (inbound).
        await uc.execute(
            conversation_id=conv.id,
            body="Recruiter follow-up",
            direction=Direction.inbound,
            channel=Channel.email,
            source=MessageSource.paste,
            sent_at=_BASE_TIME + timedelta(hours=2),
        )

        updated = await conversations.get(conv.id)
        assert updated is not None
        assert updated.needs_response is True

    async def test_needs_response_persisted_after_append(self) -> None:
        """Ensure the conversation in the repo is actually updated (not just transient)."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(
            contacts, conversations, messages, stage_events,
            first_direction=Direction.inbound,
        )
        uc = AppendMessage(conversations=conversations, messages=messages)

        await uc.execute(
            conversation_id=conv.id,
            body="reply",
            direction=Direction.outbound,
            channel=Channel.email,
            source=MessageSource.manual,
            sent_at=_BASE_TIME + timedelta(hours=1),
        )

        # Re-fetch from repo to confirm the update was persisted.
        stored = await conversations.get(conv.id)
        assert stored is not None
        assert stored.needs_response is False


# ---------------------------------------------------------------------------
# NotFoundError for unknown conversation
# ---------------------------------------------------------------------------


class TestAppendMessageNotFound:
    async def test_not_found_error_for_unknown_conversation(self) -> None:
        _, conversations, messages, _ = _make_repos()
        uc = AppendMessage(conversations=conversations, messages=messages)

        with pytest.raises(NotFoundError):
            await uc.execute(
                conversation_id=uuid4(),
                body="should fail",
                direction=Direction.inbound,
                channel=Channel.email,
                source=MessageSource.paste,
                sent_at=_BASE_TIME,
            )

    async def test_not_found_error_is_subclass_of_app_error(self) -> None:
        from shared.errors import AppError

        _, conversations, messages, _ = _make_repos()
        uc = AppendMessage(conversations=conversations, messages=messages)

        with pytest.raises(AppError):
            await uc.execute(
                conversation_id=uuid4(),
                body="should fail",
                direction=Direction.inbound,
                channel=Channel.email,
                source=MessageSource.paste,
                sent_at=_BASE_TIME,
            )
