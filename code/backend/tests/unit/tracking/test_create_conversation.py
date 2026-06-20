"""Unit tests for CreateConversation use case (FR-09/FR-10).

Tests cover:
- Defaults: direction=inbound, stage=new, status=open.
- First message stored verbatim and linked to the conversation.
- A creation StageEvent (from_stage=None, to_stage=new) is written.
- needs_response=True when the first message is inbound.
- needs_response=False when the first message is outbound.
- An existing contact with the same email is reused, not duplicated.
- A contact with no email always creates a new contact record.
"""

from datetime import UTC, datetime

import pytest

from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)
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

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


def _make_use_case() -> tuple[
    CreateConversation,
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
]:
    contacts = InMemoryContactRepository()
    conversations = InMemoryConversationRepository()
    messages = InMemoryMessageRepository()
    stage_events = InMemoryStageEventRepository()
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    return uc, contacts, conversations, messages, stage_events


def _make_contact(**overrides: object) -> Contact:
    defaults: dict[str, object] = {
        "name": "Alice Recruiter",
        "email": "alice@talent.example",
    }
    defaults.update(overrides)
    return Contact(**defaults)  # type: ignore[arg-type]


async def _execute(
    uc: CreateConversation,
    contact: Contact | None = None,
    **overrides: object,
) -> Conversation:
    if contact is None:
        contact = _make_contact()
    defaults: dict[str, object] = dict(
        contact=contact,
        channel=Channel.email,
        body="Hi, are you open to a new role?",
        sent_at=_NOW,
        source=MessageSource.paste,
    )
    defaults.update(overrides)
    return await uc.execute(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------


class TestCreateConversationDefaults:
    async def test_returns_conversation_domain_object(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc)
        assert isinstance(result, Conversation)

    async def test_stage_defaults_to_new(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc)
        assert result.stage is ConversationStage.new

    async def test_status_defaults_to_open(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc)
        assert result.status is ConversationStatus.open

    async def test_direction_defaults_to_inbound(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc)
        assert result.direction is Direction.inbound

    async def test_result_has_server_assigned_id(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc)
        assert result.id is not None

    async def test_hiring_company_stored_when_given(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc, hiring_company="Globex Corp")
        assert result.hiring_company == "Globex Corp"

    async def test_role_title_stored_when_given(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc, role_title="Staff Engineer")
        assert result.role_title == "Staff Engineer"


# ---------------------------------------------------------------------------
# First message stored verbatim and linked
# ---------------------------------------------------------------------------


class TestCreateConversationFirstMessage:
    async def test_one_message_created(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc)
        assert messages.count() == 1

    async def test_message_body_stored_verbatim(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        body = "Hi Mikhail,\n\nWe have a role with   odd spacing.\n\tTabbed line."
        await _execute(uc, body=body)
        stored = messages.all_messages()[0]
        assert stored.body == body

    async def test_message_linked_to_conversation(self) -> None:
        uc, _, conversations, messages, _ = _make_use_case()
        conv = await _execute(uc)
        stored_msg = messages.all_messages()[0]
        assert stored_msg.conversation_id == conv.id

    async def test_message_direction_matches_call(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc, direction=Direction.inbound)
        assert messages.all_messages()[0].direction is Direction.inbound

    async def test_message_channel_matches_call(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc, channel=Channel.linkedin)
        assert messages.all_messages()[0].channel is Channel.linkedin

    async def test_message_source_matches_call(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc, source=MessageSource.manual)
        assert messages.all_messages()[0].source is MessageSource.manual

    async def test_message_sent_at_matches_call(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc, sent_at=_NOW)
        assert messages.all_messages()[0].sent_at == _NOW

    async def test_message_external_id_stored_when_given(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc, external_id="ext-abc-123")
        assert messages.all_messages()[0].external_id == "ext-abc-123"

    async def test_message_external_id_none_by_default(self) -> None:
        uc, _, _, messages, _ = _make_use_case()
        await _execute(uc)
        assert messages.all_messages()[0].external_id is None


# ---------------------------------------------------------------------------
# Creation StageEvent None → new
# ---------------------------------------------------------------------------


class TestCreateConversationStageEvent:
    async def test_one_stage_event_created(self) -> None:
        uc, _, _, _, stage_events = _make_use_case()
        await _execute(uc)
        assert stage_events.count() == 1

    async def test_stage_event_from_stage_is_none(self) -> None:
        uc, _, _, _, stage_events = _make_use_case()
        await _execute(uc)
        event = stage_events.all_events()[0]
        assert event.from_stage is None

    async def test_stage_event_to_stage_is_new(self) -> None:
        uc, _, _, _, stage_events = _make_use_case()
        await _execute(uc)
        event = stage_events.all_events()[0]
        assert event.to_stage is ConversationStage.new

    async def test_stage_event_linked_to_conversation(self) -> None:
        uc, _, conversations, _, stage_events = _make_use_case()
        conv = await _execute(uc)
        event = stage_events.all_events()[0]
        assert event.conversation_id == conv.id


# ---------------------------------------------------------------------------
# needs_response driven by compute_needs_response
# ---------------------------------------------------------------------------


class TestCreateConversationNeedsResponse:
    async def test_inbound_first_message_sets_needs_response_true(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc, direction=Direction.inbound)
        assert result.needs_response is True

    async def test_outbound_first_message_sets_needs_response_false(self) -> None:
        uc, *_ = _make_use_case()
        result = await _execute(uc, direction=Direction.outbound)
        assert result.needs_response is False


# ---------------------------------------------------------------------------
# Contact reuse / deduplication by email
# ---------------------------------------------------------------------------


class TestCreateConversationContactReuse:
    async def test_new_contact_is_persisted(self) -> None:
        uc, contacts, *_ = _make_use_case()
        await _execute(uc, contact=_make_contact(email="new@example.com"))
        assert contacts.count() == 1

    async def test_existing_contact_with_same_email_is_reused(self) -> None:
        uc, contacts, conversations, *_ = _make_use_case()
        # Pre-insert a contact with a known email.
        existing = await contacts.add(_make_contact(email="known@example.com"))

        # Execute with a new Contact object but the same email.
        conv = await _execute(uc, contact=_make_contact(email="known@example.com"))

        # Only the pre-existing contact should exist (no duplicate).
        assert contacts.count() == 1
        assert conv.contact_id == existing.id

    async def test_existing_contact_not_duplicated(self) -> None:
        uc, contacts, *_ = _make_use_case()
        await contacts.add(_make_contact(email="dupe@example.com"))
        await _execute(uc, contact=_make_contact(email="dupe@example.com"))
        assert contacts.count() == 1

    async def test_contact_with_no_email_always_creates_new(self) -> None:
        uc, contacts, *_ = _make_use_case()
        await contacts.add(_make_contact(email=None))
        # Second contact without email: must NOT match the first.
        await _execute(uc, contact=_make_contact(email=None))
        # Both records must exist.
        assert contacts.count() == 2

    async def test_conversation_linked_to_reused_contact(self) -> None:
        uc, contacts, conversations, *_ = _make_use_case()
        existing = await contacts.add(_make_contact(email="link@example.com"))
        conv = await _execute(uc, contact=_make_contact(email="link@example.com"))
        assert conv.contact_id == existing.id
