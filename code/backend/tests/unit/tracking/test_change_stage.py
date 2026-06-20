"""Unit tests for ChangeStage use case (FR-10).

Tests cover:
- Moving to a non-terminal stage writes a StageEvent with correct from/to and
  updates the conversation's stage field.
- Moving to closed without an outcome raises ValidationError.
- Moving to closed with outcome=won works and sets the outcome on the conversation.
- Moving to closed with outcome=lost works.
- NotFoundError for an unknown conversation_id.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    Direction,
    MessageSource,
)
from shared.errors import NotFoundError, ValidationError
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
) -> Conversation:
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    contact = Contact(name="Bob Recruiter", email="bob@talent.example")
    return await uc.execute(
        contact=contact,
        channel=Channel.email,
        body="Initial inbound message",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
    )


# ---------------------------------------------------------------------------
# Moving to a non-terminal stage
# ---------------------------------------------------------------------------


class TestChangeStageNonTerminal:
    async def test_returns_conversation_domain_object(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.researching,
        )
        assert isinstance(result, Conversation)

    async def test_conversation_stage_updated_to_interview(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.interview,
        )
        assert result.stage is ConversationStage.interview

    async def test_stage_event_written_with_correct_from_stage(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        # After CreateConversation the stage is 'new'; the creation event is already there.
        initial_event_count = stage_events.count()

        uc = ChangeStage(conversations=conversations, stage_events=stage_events)
        await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.interview,
        )

        # One new event should have been added.
        assert stage_events.count() == initial_event_count + 1
        # The most recent event corresponds to the transition just made.
        all_events = await stage_events.list_by_conversation(conv.id)
        latest = all_events[-1]
        assert latest.from_stage is ConversationStage.new
        assert latest.to_stage is ConversationStage.interview

    async def test_stage_event_linked_to_conversation(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)
        await uc.execute(conversation_id=conv.id, to_stage=ConversationStage.replied)

        all_events = await stage_events.list_by_conversation(conv.id)
        latest = all_events[-1]
        assert latest.conversation_id == conv.id

    async def test_conversation_persisted_with_new_stage(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)
        await uc.execute(conversation_id=conv.id, to_stage=ConversationStage.in_conversation)

        stored = await conversations.get(conv.id)
        assert stored is not None
        assert stored.stage is ConversationStage.in_conversation


# ---------------------------------------------------------------------------
# Moving to closed — requires outcome
# ---------------------------------------------------------------------------


class TestChangeStageClosed:
    async def test_closed_without_outcome_raises_validation_error(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=conv.id,
                to_stage=ConversationStage.closed,
                outcome=None,
            )

    async def test_closed_with_won_does_not_raise(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        # Should not raise.
        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.closed,
            outcome=ConversationOutcome.won,
        )
        assert isinstance(result, Conversation)

    async def test_closed_with_won_sets_outcome_on_conversation(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.closed,
            outcome=ConversationOutcome.won,
        )
        assert result.outcome is ConversationOutcome.won

    async def test_closed_with_won_sets_stage_to_closed(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.closed,
            outcome=ConversationOutcome.won,
        )
        assert result.stage is ConversationStage.closed

    async def test_closed_with_lost_does_not_raise(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        result = await uc.execute(
            conversation_id=conv.id,
            to_stage=ConversationStage.closed,
            outcome=ConversationOutcome.lost,
        )
        assert result.outcome is ConversationOutcome.lost

    async def test_closed_without_outcome_no_stage_event_written(self) -> None:
        """When the call is rejected by ensure_outcome_for_close, no event is written."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        before_count = stage_events.count()
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=conv.id,
                to_stage=ConversationStage.closed,
                outcome=None,
            )
        # Verify no extra event was written.
        assert stage_events.count() == before_count


# ---------------------------------------------------------------------------
# NotFoundError
# ---------------------------------------------------------------------------


class TestChangeStageNotFound:
    async def test_not_found_for_unknown_conversation(self) -> None:
        _, conversations, _, stage_events = _make_repos()
        uc = ChangeStage(conversations=conversations, stage_events=stage_events)

        with pytest.raises(NotFoundError):
            await uc.execute(
                conversation_id=uuid4(),
                to_stage=ConversationStage.researching,
            )
