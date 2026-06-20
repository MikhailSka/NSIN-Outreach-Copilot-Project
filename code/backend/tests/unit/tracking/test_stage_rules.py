"""Unit tests for the FR-10 stage-derivation rules (pure, no I/O).

Covers the two helpers ``ClassifyStage`` is built on:
- ``structural_stage_floor`` — the direction-only lower bound on the stage.
- ``advance_stage`` — the monotonic, never-regress, never-AI-close merge.
"""

from datetime import UTC, datetime

from features.tracking.application.use_cases.classify_stage import build_stage_prompt
from features.tracking.domain.models import Message
from features.tracking.domain.rules import advance_stage, structural_stage_floor
from shared.db.enums import Channel, ConversationStage, Direction, MessageSource


def _msg(direction: Direction, *, minute: int = 0) -> Message:
    return Message(
        direction=direction,
        channel=Channel.email,
        body="hello",
        source=MessageSource.import_,
        sent_at=datetime(2026, 5, 1, 9, minute, tzinfo=UTC),
    )


class TestStructuralStageFloor:
    def test_empty_thread_is_new(self) -> None:
        assert structural_stage_floor([]) is ConversationStage.new

    def test_only_inbound_is_new(self) -> None:
        msgs = [_msg(Direction.inbound, minute=m) for m in range(3)]
        assert structural_stage_floor(msgs) is ConversationStage.new

    def test_one_reply_is_replied(self) -> None:
        # One inbound, one of our replies → we've engaged, but it's still early.
        msgs = [_msg(Direction.inbound, minute=0), _msg(Direction.outbound, minute=1)]
        assert structural_stage_floor(msgs) is ConversationStage.replied

    def test_back_and_forth_is_in_conversation(self) -> None:
        # Two+ inbound with at least one reply → a real back-and-forth.
        msgs = [
            _msg(Direction.inbound, minute=0),
            _msg(Direction.outbound, minute=1),
            _msg(Direction.inbound, minute=2),
        ]
        assert structural_stage_floor(msgs) is ConversationStage.in_conversation

    def test_floor_never_reaches_interview_or_offer(self) -> None:
        # Even a long engaged thread floors at in_conversation — interview/offer need
        # message CONTENT, which the floor never reads.
        msgs = [_msg(Direction.inbound, minute=m) for m in range(5)]
        msgs += [_msg(Direction.outbound, minute=m + 5) for m in range(5)]
        floor = structural_stage_floor(msgs)
        assert floor not in {ConversationStage.interview, ConversationStage.offer}


class TestAdvanceStage:
    def test_advances_to_a_later_candidate(self) -> None:
        assert advance_stage(ConversationStage.new, ConversationStage.replied) is (
            ConversationStage.replied
        )

    def test_never_regresses_below_current(self) -> None:
        assert advance_stage(ConversationStage.replied, ConversationStage.new) is (
            ConversationStage.replied
        )

    def test_picks_the_furthest_among_several(self) -> None:
        result = advance_stage(
            ConversationStage.new,
            ConversationStage.in_conversation,
            ConversationStage.interview,
        )
        assert result is ConversationStage.interview

    def test_none_candidate_is_ignored(self) -> None:
        assert advance_stage(ConversationStage.new, None) is ConversationStage.new

    def test_ai_never_closes_a_conversation(self) -> None:
        # A 'closed' candidate is rejected — only a human closes (with an outcome).
        assert advance_stage(ConversationStage.offer, ConversationStage.closed) is (
            ConversationStage.offer
        )

    def test_closed_candidate_rejected_but_others_still_apply(self) -> None:
        result = advance_stage(
            ConversationStage.new,
            ConversationStage.closed,
            ConversationStage.interview,
        )
        assert result is ConversationStage.interview

    def test_already_closed_current_is_left_closed(self) -> None:
        # The use-case guards this earlier, but the rule still never regresses a close.
        assert advance_stage(ConversationStage.closed, ConversationStage.interview) is (
            ConversationStage.closed
        )

    def test_no_candidates_returns_current(self) -> None:
        assert advance_stage(ConversationStage.researching) is (
            ConversationStage.researching
        )


class TestStagePrompt:
    def test_labels_each_side_and_includes_bodies(self) -> None:
        msgs = [
            Message(
                direction=Direction.inbound,
                channel=Channel.email,
                body="Are you open to a Senior role?",
                source=MessageSource.import_,
                sent_at=datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
            ),
            Message(
                direction=Direction.outbound,
                channel=Channel.email,
                body="Yes, happy to chat.",
                source=MessageSource.import_,
                sent_at=datetime(2026, 5, 1, 9, 5, tzinfo=UTC),
            ),
        ]
        prompt = build_stage_prompt(msgs)
        assert "Recruiter" in prompt  # inbound side
        assert "You" in prompt  # the owner's reply
        assert "Are you open to a Senior role?" in prompt
        assert "Yes, happy to chat." in prompt
