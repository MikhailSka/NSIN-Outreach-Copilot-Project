"""Unit tests for ClassifyStage use case (FR-10).

Tests cover:
- The LLM read advances an engaged thread to interview/offer and writes ONE stage_event.
- A degraded LLM (junk JSON, or a provider error) still advances via the structural floor.
- The merge is monotonic: never regresses, never reopens/closes via the AI.
- No-ops (already at target, closed, no messages) write nothing and never call the LLM
  needlessly.
- The label coercion tolerates a capitalised stage; an offer is detected.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.tracking.application.use_cases.classify_stage import ClassifyStage
from features.tracking.domain.models import Conversation, Message
from shared.db.enums import Channel, ConversationStage, Direction, MessageSource
from tests.fakes.tracking_fakes import (
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


class _RaisingLLM:
    """An LLM provider whose ``generate`` always errors — the provider-down path."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def generate(self, prompt: str, **_: object) -> str:
        self.calls.append(prompt)
        raise RuntimeError("provider unavailable")


def _make_repos() -> tuple[
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
]:
    return (
        InMemoryConversationRepository(),
        InMemoryMessageRepository(),
        InMemoryStageEventRepository(),
    )


async def _seed(
    conversations: InMemoryConversationRepository,
    messages: InMemoryMessageRepository,
    *,
    directions: Sequence[Direction],
    stage: ConversationStage | None = None,
) -> Conversation:
    """Create a conversation (default stage 'new') with one message per direction."""
    conv = await conversations.add(
        Conversation(contact_id=uuid4(), hiring_company="Acme", stage=stage)
    )
    for index, direction in enumerate(directions):
        await messages.add(
            Message(
                direction=direction,
                channel=Channel.email,
                body=f"message {index}",
                source=MessageSource.import_,
                sent_at=_NOW.replace(minute=index),
                conversation_id=conv.id,
            )
        )
    return conv


class TestClassifyAdvances:
    async def test_llm_interview_advances_new_to_interview(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound, Direction.outbound, Direction.inbound],
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "interview"}']),
        )

        result = await uc.execute(conversation_id=conv.id)

        assert result is ConversationStage.interview
        stored = await conversations.get(conv.id)
        assert stored is not None and stored.stage is ConversationStage.interview

    async def test_one_stage_event_with_correct_from_and_to(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound, Direction.outbound, Direction.inbound],
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "offer"}']),
        )

        await uc.execute(conversation_id=conv.id)

        assert stage_events.count() == 1
        events = await stage_events.list_by_conversation(conv.id)
        assert events[-1].from_stage is ConversationStage.new
        assert events[-1].to_stage is ConversationStage.offer

    async def test_capitalised_label_is_coerced(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations, messages, directions=[Direction.inbound, Direction.outbound]
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "Interview"}']),
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is ConversationStage.interview


class TestDegradesToFloor:
    async def test_junk_json_falls_back_to_structural_floor(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        # One reply → floor is 'replied'; the model output is unusable.
        conv = await _seed(
            conversations, messages, directions=[Direction.inbound, Direction.outbound]
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=["not json at all"]),
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is ConversationStage.replied

    async def test_provider_error_falls_back_to_structural_floor(self) -> None:
        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound, Direction.outbound, Direction.inbound],
        )
        llm = _RaisingLLM()
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=llm,
        )

        result = await uc.execute(conversation_id=conv.id)
        # Floor for 2 inbound + 1 outbound is in_conversation; the provider still errored.
        assert result is ConversationStage.in_conversation
        assert llm.calls  # it was attempted before degrading

    async def test_model_cannot_close_a_conversation(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations, messages, directions=[Direction.inbound, Direction.outbound]
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "closed"}']),
        )

        # 'closed' is not classifiable → degrades to None → floor ('replied') wins.
        result = await uc.execute(conversation_id=conv.id)
        assert result is ConversationStage.replied


class TestNoOps:
    async def test_no_op_when_already_at_target(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound, Direction.outbound, Direction.inbound],
            stage=ConversationStage.interview,
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "in_conversation"}']),
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is None
        assert stage_events.count() == 0
        stored = await conversations.get(conv.id)
        assert stored is not None and stored.stage is ConversationStage.interview

    async def test_never_regresses_on_a_cold_model_read(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound],
            stage=ConversationStage.in_conversation,
        )
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "new"}']),
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is None
        stored = await conversations.get(conv.id)
        assert stored is not None and stored.stage is ConversationStage.in_conversation

    async def test_closed_conversation_is_never_touched(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await _seed(
            conversations,
            messages,
            directions=[Direction.inbound, Direction.outbound],
            stage=ConversationStage.closed,
        )
        llm = FakeLLM(responses=['{"stage": "offer"}'])
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=llm,
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is None
        assert llm.calls == []  # short-circuits before the LLM
        stored = await conversations.get(conv.id)
        assert stored is not None and stored.stage is ConversationStage.closed

    async def test_no_messages_is_a_no_op(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        conv = await conversations.add(Conversation(contact_id=uuid4()))
        llm = FakeLLM(responses=['{"stage": "interview"}'])
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=llm,
        )

        result = await uc.execute(conversation_id=conv.id)
        assert result is None
        assert llm.calls == []

    async def test_unknown_conversation_is_a_no_op(self) -> None:
        from shared.llm.adapters.fake import FakeLLM

        conversations, messages, stage_events = _make_repos()
        uc = ClassifyStage(
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            llm=FakeLLM(responses=['{"stage": "interview"}']),
        )

        assert await uc.execute(conversation_id=uuid4()) is None
