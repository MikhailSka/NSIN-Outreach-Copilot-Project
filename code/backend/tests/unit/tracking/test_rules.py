"""Unit tests for features.tracking.domain.rules (FR-09/FR-10).

Tests cover:
- compute_needs_response: empty list → False; single inbound → True;
  single outbound → False; latest by sent_at wins (not insertion order).
- ensure_outcome_for_close: closed+None → ValidationError;
  closed+won → no raise; any non-closed stage+None → no raise.
"""

from datetime import UTC, datetime, timedelta

import pytest

from features.tracking.domain.rules import (
    compute_needs_response,
    ensure_outcome_for_close,
)
from features.tracking.domain.models import Message
from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    Direction,
    MessageSource,
)
from shared.errors import ValidationError


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BASE_TIME = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


def _msg(
    direction: Direction,
    sent_at: datetime,
    *,
    body: str = "test body",
) -> Message:
    return Message(
        direction=direction,
        channel=Channel.email,
        body=body,
        source=MessageSource.paste,
        sent_at=sent_at,
    )


# ---------------------------------------------------------------------------
# compute_needs_response
# ---------------------------------------------------------------------------


class TestComputeNeedsResponse:
    def test_empty_list_returns_false(self) -> None:
        assert compute_needs_response([]) is False

    def test_single_inbound_returns_true(self) -> None:
        msgs = [_msg(Direction.inbound, _BASE_TIME)]
        assert compute_needs_response(msgs) is True

    def test_single_outbound_returns_false(self) -> None:
        msgs = [_msg(Direction.outbound, _BASE_TIME)]
        assert compute_needs_response(msgs) is False

    def test_latest_by_sent_at_is_inbound_returns_true(self) -> None:
        """Insertion order should not matter — latest sent_at wins."""
        msgs = [
            # inserted first but later in time → outbound
            _msg(Direction.outbound, _BASE_TIME + timedelta(hours=2), body="outbound reply"),
            # inserted second but earlier in time → inbound
            _msg(Direction.inbound, _BASE_TIME, body="initial inbound"),
            # inserted third, most recent → inbound
            _msg(Direction.inbound, _BASE_TIME + timedelta(hours=5), body="follow-up inbound"),
        ]
        assert compute_needs_response(msgs) is True

    def test_latest_by_sent_at_is_outbound_returns_false(self) -> None:
        """Even when earlier messages are inbound, latest outbound → False."""
        msgs = [
            # Most recent — outbound
            _msg(Direction.outbound, _BASE_TIME + timedelta(hours=3), body="our reply"),
            # Older inbound messages should be ignored
            _msg(Direction.inbound, _BASE_TIME, body="recruiter msg 1"),
            _msg(Direction.inbound, _BASE_TIME + timedelta(hours=1), body="recruiter msg 2"),
        ]
        assert compute_needs_response(msgs) is False

    def test_multiple_same_direction_inbound_returns_true(self) -> None:
        msgs = [
            _msg(Direction.inbound, _BASE_TIME),
            _msg(Direction.inbound, _BASE_TIME + timedelta(hours=1)),
        ]
        assert compute_needs_response(msgs) is True

    def test_multiple_same_direction_outbound_returns_false(self) -> None:
        msgs = [
            _msg(Direction.outbound, _BASE_TIME),
            _msg(Direction.outbound, _BASE_TIME + timedelta(hours=1)),
        ]
        assert compute_needs_response(msgs) is False

    def test_uses_sent_at_not_insertion_order(self) -> None:
        """Critical: list is in reverse-chronological insertion order;
        function must still pick the latest sent_at."""
        latest_inbound = _msg(Direction.inbound, _BASE_TIME + timedelta(days=1), body="newest")
        earlier_outbound = _msg(Direction.outbound, _BASE_TIME, body="older")
        # Latest sent_at is inbound — answer must be True even if outbound is last in list
        msgs = [earlier_outbound, latest_inbound]
        assert compute_needs_response(msgs) is True

        # Now flip: latest is outbound
        latest_outbound = _msg(Direction.outbound, _BASE_TIME + timedelta(days=1), body="newest out")
        earlier_inbound = _msg(Direction.inbound, _BASE_TIME, body="older in")
        msgs2 = [later := latest_outbound, earlier_inbound]  # noqa: F841
        msgs2 = [latest_outbound, earlier_inbound]
        assert compute_needs_response(msgs2) is False


# ---------------------------------------------------------------------------
# ensure_outcome_for_close
# ---------------------------------------------------------------------------


class TestEnsureOutcomeForClose:
    def test_closed_with_no_outcome_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            ensure_outcome_for_close(ConversationStage.closed, None)

    def test_closed_with_won_does_not_raise(self) -> None:
        # Should complete without raising
        ensure_outcome_for_close(ConversationStage.closed, ConversationOutcome.won)

    def test_closed_with_lost_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.closed, ConversationOutcome.lost)

    def test_researching_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.researching, None)

    def test_new_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.new, None)

    def test_interview_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.interview, None)

    def test_offer_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.offer, None)

    def test_replied_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.replied, None)

    def test_in_conversation_with_no_outcome_does_not_raise(self) -> None:
        ensure_outcome_for_close(ConversationStage.in_conversation, None)

    def test_validation_error_is_raised_not_base_exception(self) -> None:
        """Confirm it's the shared ValidationError, not e.g. ValueError."""
        from shared.errors import ValidationError as AppValidationError

        with pytest.raises(AppValidationError):
            ensure_outcome_for_close(ConversationStage.closed, None)
