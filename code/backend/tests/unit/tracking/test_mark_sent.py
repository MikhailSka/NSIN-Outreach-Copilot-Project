"""Unit tests for the MarkSent use-case (FR-15).

MarkSent records that the user sent their (edited) reply on their own channel —
the app never transmits anything itself (FR-15). It appends an OUTBOUND message
with the verbatim ``final_body`` (FR-09), recomputes ``needs_response`` from the
full thread (it clears, since the latest message is now outbound), and advances
the stage from ``new``/``researching`` → ``replied`` (FR-10), writing a stage_event.

Idempotency (FR-15 error scenario "mark-sent on an already-sent draft → no
duplicate outbound message"): if the latest message is already outbound with the
same ``final_body``, the use-case returns the conversation unchanged without
appending a second outbound or writing another stage_event.

All tests use the in-memory tracking fakes.

Scenarios:
1. Appends an outbound message with the verbatim final_body.
2. ``needs_response`` becomes False.
3. Stage advances new → replied with a stage_event.
4. ``researching`` also advances to ``replied``.
5. Idempotent — calling twice with the same body does NOT append a second outbound.
6. A different final_body on the second call DOES append again.
7. NotFoundError for an unknown conversation.
8. A conversation already at ``interview`` is NOT downgraded (only advances from new/researching).
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)

# Production module — does NOT exist yet (RED phase).
from features.tracking.application.use_cases.mark_sent import MarkSent
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    Channel,
    ConversationStage,
    Direction,
    MessageSource,
)
from shared.errors import AppError, NotFoundError
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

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
) -> Conversation:
    """Seed a new conversation (inbound first message → needs_response=True, stage new)."""
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    return await uc.execute(
        contact=Contact(name="Recruiter", email="r@example.com"),
        channel=Channel.email,
        body="Hi Mikhail, we have a role for you.",
        sent_at=_BASE_TIME,
        source=MessageSource.paste,
        direction=Direction.inbound,
    )


def _make_uc(
    conversations: InMemoryConversationRepository,
    messages: InMemoryMessageRepository,
    stage_events: InMemoryStageEventRepository,
) -> MarkSent:
    return MarkSent(
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )


# ---------------------------------------------------------------------------
# 1-3. Happy path — appends outbound, clears needs_response, advances stage
# ---------------------------------------------------------------------------


class TestMarkSentHappyPath:
    async def test_returns_conversation(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="My reply.")
        assert isinstance(result, Conversation)

    async def test_appends_outbound_message(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="My reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = [m for m in thread if m.direction is Direction.outbound]
        assert len(outbound) == 1

    async def test_outbound_message_body_verbatim(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        body = "Thanks!\nLooking forward.\n\n— Mikhail"
        await uc.execute(conversation_id=conv.id, final_body=body)

        thread = await messages.list_by_conversation(conv.id)
        outbound = next(m for m in thread if m.direction is Direction.outbound)
        assert outbound.body == body

    async def test_outbound_message_source_is_manual(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = next(m for m in thread if m.direction is Direction.outbound)
        assert outbound.source is MessageSource.manual

    async def test_outbound_message_uses_conversation_channel(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = next(m for m in thread if m.direction is Direction.outbound)
        assert outbound.channel is conv.channel

    async def test_outbound_message_has_sent_at(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = next(m for m in thread if m.direction is Direction.outbound)
        assert outbound.sent_at is not None

    async def test_needs_response_becomes_false(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        # Sanity: inbound first message → needs_response is True.
        before = await conversations.get(conv.id)
        assert before is not None
        assert before.needs_response is True

        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="Reply.")
        assert result.needs_response is False

    async def test_needs_response_persisted_false(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        stored = await conversations.get(conv.id)
        assert stored is not None
        assert stored.needs_response is False

    async def test_stage_advances_new_to_replied(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        assert conv.stage is ConversationStage.new

        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="Reply.")
        assert result.stage is ConversationStage.replied

    async def test_stage_event_written_on_advance(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        # CreateConversation already wrote one stage_event (None → new).
        events_before = await stage_events.list_by_conversation(conv.id)

        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        events_after = await stage_events.list_by_conversation(conv.id)
        assert len(events_after) == len(events_before) + 1
        latest = events_after[-1]
        assert latest.from_stage is ConversationStage.new
        assert latest.to_stage is ConversationStage.replied

    async def test_stage_advances_researching_to_replied(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        # Move to researching first.
        await ChangeStage(
            conversations=conversations, stage_events=stage_events
        ).execute(conversation_id=conv.id, to_stage=ConversationStage.researching)

        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="Reply.")
        assert result.stage is ConversationStage.replied


# ---------------------------------------------------------------------------
# 4. Idempotency — no duplicate outbound on re-send with the same body
# ---------------------------------------------------------------------------


class TestMarkSentIdempotency:
    async def test_second_call_same_body_does_not_append(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        thread_after_first = await messages.list_by_conversation(conv.id)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        thread_after_second = await messages.list_by_conversation(conv.id)

        assert len(thread_after_second) == len(thread_after_first)

    async def test_second_call_same_body_only_one_outbound(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        await uc.execute(conversation_id=conv.id, final_body="Same reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = [m for m in thread if m.direction is Direction.outbound]
        assert len(outbound) == 1

    async def test_second_call_same_body_no_extra_stage_event(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        events_after_first = await stage_events.list_by_conversation(conv.id)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        events_after_second = await stage_events.list_by_conversation(conv.id)

        assert len(events_after_second) == len(events_after_first)

    async def test_second_call_returns_conversation_unchanged(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)

        await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        result = await uc.execute(conversation_id=conv.id, final_body="Same reply.")
        assert result.stage is ConversationStage.replied
        assert result.needs_response is False

    async def test_different_body_does_append_again(self) -> None:
        """A genuinely new sent body is appended (idempotency keys on the last body)."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        uc = _make_uc(conversations, messages, stage_events)

        await uc.execute(conversation_id=conv.id, final_body="First reply.")
        await uc.execute(conversation_id=conv.id, final_body="Second, different reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = [m for m in thread if m.direction is Direction.outbound]
        assert len(outbound) == 2


# ---------------------------------------------------------------------------
# 5. Stage is only advanced, never downgraded
# ---------------------------------------------------------------------------


class TestMarkSentStageGuard:
    async def test_interview_stage_not_downgraded(self) -> None:
        """A conversation already past 'replied' keeps its stage on mark-sent."""
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        await ChangeStage(
            conversations=conversations, stage_events=stage_events
        ).execute(conversation_id=conv.id, to_stage=ConversationStage.interview)

        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="Reply.")
        assert result.stage is ConversationStage.interview

    async def test_interview_stage_no_advance_stage_event(self) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        await ChangeStage(
            conversations=conversations, stage_events=stage_events
        ).execute(conversation_id=conv.id, to_stage=ConversationStage.interview)
        events_before = await stage_events.list_by_conversation(conv.id)

        uc = _make_uc(conversations, messages, stage_events)
        await uc.execute(conversation_id=conv.id, final_body="Reply.")

        events_after = await stage_events.list_by_conversation(conv.id)
        # Mark-sent still appends an outbound + clears needs_response, but writes
        # NO stage_event because the stage did not change.
        assert len(events_after) == len(events_before)

    async def test_interview_still_appends_outbound_and_clears_needs_response(
        self,
    ) -> None:
        contacts, conversations, messages, stage_events = _make_repos()
        conv = await _seed_conversation(contacts, conversations, messages, stage_events)
        await ChangeStage(
            conversations=conversations, stage_events=stage_events
        ).execute(conversation_id=conv.id, to_stage=ConversationStage.interview)

        uc = _make_uc(conversations, messages, stage_events)
        result = await uc.execute(conversation_id=conv.id, final_body="Reply.")

        thread = await messages.list_by_conversation(conv.id)
        outbound = [m for m in thread if m.direction is Direction.outbound]
        assert len(outbound) == 1
        assert result.needs_response is False


# ---------------------------------------------------------------------------
# 6. NotFoundError for unknown conversation
# ---------------------------------------------------------------------------


class TestMarkSentNotFound:
    async def test_raises_not_found_for_unknown_conversation(self) -> None:
        _, conversations, messages, stage_events = _make_repos()
        uc = _make_uc(conversations, messages, stage_events)
        with pytest.raises(NotFoundError):
            await uc.execute(conversation_id=uuid4(), final_body="Reply.")

    async def test_not_found_is_app_error(self) -> None:
        _, conversations, messages, stage_events = _make_repos()
        uc = _make_uc(conversations, messages, stage_events)
        with pytest.raises(AppError):
            await uc.execute(conversation_id=uuid4(), final_body="Reply.")

    async def test_unknown_conversation_appends_nothing(self) -> None:
        _, conversations, messages, stage_events = _make_repos()
        uc = _make_uc(conversations, messages, stage_events)
        with pytest.raises(NotFoundError):
            await uc.execute(conversation_id=uuid4(), final_body="Reply.")
        assert messages.count() == 0
