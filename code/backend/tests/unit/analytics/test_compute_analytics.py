"""Unit tests for the ComputeAnalytics use-case (FR-13 / ADR-016).

Production module under test:
    features.analytics.application.use_cases.compute_analytics.ComputeAnalytics

Driven against an in-memory :class:`FakeAnalyticsQuery` (no database). They pin the
one piece of arithmetic the use-case owns — the **per-action weighted** ``time_saved``
figure (``Σ over action_event of (manual − assisted)`` per ``action_type``) — plus the
descriptive ``status_distribution`` pass-through, the FR-13 divide-by-zero rule (empty
range → ``0`` minutes, never a crash), the unknown/absent-baseline → zero-weight rule,
that the active baseline map is surfaced, and that every field of the assembled
:class:`Analytics` is populated and the date range forwarded verbatim.

CONTRACT CHANGE (item 3): the old ``(manual − assisted) × conversation_count`` model is
replaced — ``ComputeAnalytics`` now takes a per-action baseline map (not two ints) and
weights the ``action_event`` counts, so time-saved tracks WORK DONE, not volume. The old
``test_minutes_saved_uses_injected_baselines`` / ``processed`` assertions are rewritten
accordingly.
"""

from __future__ import annotations

from datetime import date

import pytest

from features.analytics.application.use_cases.compute_analytics import ComputeAnalytics
from features.analytics.domain.models import (
    ActionCount,
    Analytics,
    AnalyticsRange,
    ChannelMixItem,
    DayActionCount,
    FunnelStage,
    ResponseRate,
    StatusCount,
    TimeSaved,
    VolumePoint,
)
from shared.db.enums import (
    ActionEventType,
    Channel,
    ConversationStage,
    ConversationStatus,
)
from tests.fakes.analytics_fakes import FakeAnalyticsQuery

pytestmark = pytest.mark.asyncio

# A representative per-action baseline map (FR-13 documented defaults) for the tests.
BASELINES: dict[ActionEventType, tuple[int, int]] = {
    ActionEventType.filter: (3, 0),
    ActionEventType.extract: (10, 1),
    ActionEventType.research: (30, 2),
    ActionEventType.draft: (40, 3),
    ActionEventType.ai_edit: (10, 1),
    ActionEventType.import_: (5, 0),
    ActionEventType.message_added: (5, 1),
    ActionEventType.note_added: (5, 1),
}


def _make_uc(
    query: FakeAnalyticsQuery,
    *,
    baselines: dict[ActionEventType, tuple[int, int]] | None = None,
) -> ComputeAnalytics:
    return ComputeAnalytics(query=query, baselines=baselines or BASELINES)


def _breakdown(result: Analytics) -> dict[ActionEventType, int]:
    """The per-action minutes_saved from the result's breakdown, keyed by action."""
    return {item.action_type: item.minutes_saved for item in result.time_saved.breakdown}


class TestStatusDistribution:
    async def test_status_distribution_passed_through(self) -> None:
        status_distribution = [
            StatusCount(status=ConversationStatus.open, count=3),
            StatusCount(status=ConversationStatus.snoozed, count=1),
            StatusCount(status=ConversationStatus.closed, count=2),
        ]
        query = FakeAnalyticsQuery(total=6, status_distribution=status_distribution)
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.status_distribution == status_distribution

    async def test_status_distribution_empty_when_no_data(self) -> None:
        query = FakeAnalyticsQuery(total=0)
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.status_distribution == []


class TestDivideByZero:
    async def test_empty_range_minutes_saved_is_zero(self) -> None:
        # No action_event rows in range → 0 minutes, no divide-by-zero.
        query = FakeAnalyticsQuery(total=0, action_counts=[])
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.time_saved.minutes_saved == 0
        assert result.time_saved.actions_counted == 0

    async def test_empty_range_does_not_raise(self) -> None:
        query = FakeAnalyticsQuery(total=0)
        result = await _make_uc(query).execute(AnalyticsRange())
        assert isinstance(result, Analytics)
        assert result.total_conversations == 0


class TestWeightedTimeSaved:
    async def test_minutes_saved_is_sum_of_per_action_deltas(self) -> None:
        # 2 extracts (10-1=9 each) + 3 drafts (40-3=37 each) = 18 + 111 = 129.
        query = FakeAnalyticsQuery(
            total=4,
            action_counts=[
                ActionCount(action_type=ActionEventType.extract, count=2),
                ActionCount(action_type=ActionEventType.draft, count=3),
            ],
        )
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.time_saved.minutes_saved == (2 * 9) + (3 * 37)
        assert result.time_saved.actions_counted == 5

    async def test_mixed_types_sum_correctly(self) -> None:
        # filter 3/0, research 30/2, import 5/0 → 1*3 + 2*28 + 4*5 = 3 + 56 + 20 = 79.
        query = FakeAnalyticsQuery(
            action_counts=[
                ActionCount(action_type=ActionEventType.filter, count=1),
                ActionCount(action_type=ActionEventType.research, count=2),
                ActionCount(action_type=ActionEventType.import_, count=4),
            ],
        )
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.time_saved.minutes_saved == 3 + 56 + 20

    async def test_tracks_actions_not_volume(self) -> None:
        # Two pipelines with the SAME conversation count (10) but different work: one
        # generated many drafts, the other none. The drafting one must show materially
        # more saved — the figure tracks recorded actions, not conversation volume.
        drafting = FakeAnalyticsQuery(
            total=10,
            action_counts=[ActionCount(action_type=ActionEventType.draft, count=20)],
        )
        no_drafting = FakeAnalyticsQuery(
            total=10,
            action_counts=[ActionCount(action_type=ActionEventType.import_, count=10)],
        )
        drafting_saved = (await _make_uc(drafting).execute(AnalyticsRange())).time_saved
        none_saved = (await _make_uc(no_drafting).execute(AnalyticsRange())).time_saved
        # 20 drafts * 37 = 740 vs 10 imports * 5 = 50 — materially more.
        assert drafting_saved.minutes_saved == 740
        assert none_saved.minutes_saved == 50
        assert drafting_saved.minutes_saved > none_saved.minutes_saved * 5

    async def test_assisted_greater_than_manual_floors_at_zero(self) -> None:
        # A misconfigured baseline (assisted > manual) must never yield negatives.
        query = FakeAnalyticsQuery(
            action_counts=[ActionCount(action_type=ActionEventType.draft, count=3)],
        )
        result = await _make_uc(
            query, baselines={ActionEventType.draft: (3, 40)}
        ).execute(AnalyticsRange())
        assert result.time_saved.minutes_saved == 0

    async def test_unknown_baseline_counted_at_zero_weight(self) -> None:
        # An action type with NO baseline entry is counted at zero weight, never an
        # exception (FR-13 error rule) — the count is still surfaced in the breakdown.
        query = FakeAnalyticsQuery(
            action_counts=[
                ActionCount(action_type=ActionEventType.draft, count=2),
                ActionCount(action_type=ActionEventType.note_added, count=5),
            ],
        )
        result = await _make_uc(
            query, baselines={ActionEventType.draft: (40, 3)}
        ).execute(AnalyticsRange())
        # Only draft contributes: 2 * 37 = 74; note_added has no baseline → 0 weight.
        assert result.time_saved.minutes_saved == 74
        assert result.time_saved.actions_counted == 7  # the count is still tallied
        assert _breakdown(result)[ActionEventType.note_added] == 0


class TestBreakdownAndBaselineMap:
    async def test_breakdown_has_per_action_count_and_minutes(self) -> None:
        query = FakeAnalyticsQuery(
            action_counts=[
                ActionCount(action_type=ActionEventType.extract, count=2),
                ActionCount(action_type=ActionEventType.draft, count=1),
            ],
        )
        result = await _make_uc(query).execute(AnalyticsRange())
        by_action = {i.action_type: i for i in result.time_saved.breakdown}
        assert by_action[ActionEventType.extract].count == 2
        assert by_action[ActionEventType.extract].minutes_saved == 18
        assert by_action[ActionEventType.draft].count == 1
        assert by_action[ActionEventType.draft].minutes_saved == 37

    async def test_baseline_map_present_for_every_action(self) -> None:
        # FR-13 transparency: the active baseline map is surfaced (full catalogue) so the
        # chart can render it, even for actions with no rows in range.
        query = FakeAnalyticsQuery(action_counts=[])
        result = await _make_uc(query).execute(AnalyticsRange())
        mapped = {b.action_type for b in result.time_saved.baselines}
        assert mapped == set(ActionEventType)
        draft = next(
            b
            for b in result.time_saved.baselines
            if b.action_type is ActionEventType.draft
        )
        assert (draft.manual_minutes, draft.assisted_minutes) == (40, 3)


class TestAssembly:
    async def test_all_fields_populated_from_query(self) -> None:
        volume = [VolumePoint(date=date(2026, 5, 1), count=2)]
        funnel = [FunnelStage(stage=ConversationStage.new, count=5)]
        channel_mix = [ChannelMixItem(channel=Channel.email, count=4)]
        status_distribution = [
            StatusCount(status=ConversationStatus.open, count=5),
        ]
        query = FakeAnalyticsQuery(
            total=5,
            volume=volume,
            funnel=funnel,
            channel_mix=channel_mix,
            status_distribution=status_distribution,
        )
        result = await _make_uc(query).execute(AnalyticsRange())

        assert result.total_conversations == 5
        assert result.volume_over_time == volume
        assert result.funnel == funnel
        assert result.channel_mix == channel_mix
        assert result.status_distribution == status_distribution
        assert isinstance(result.time_saved, TimeSaved)

    async def test_range_is_forwarded_to_the_query(self) -> None:
        query = FakeAnalyticsQuery(total=1)
        rng = AnalyticsRange(date_from=date(2026, 1, 1), date_to=date(2026, 1, 31))
        await _make_uc(query).execute(rng)
        assert query.last_range == rng


class TestByDayAndResponseRate:
    async def test_by_day_weights_per_action_within_each_day(self) -> None:
        # day1: 2 drafts (40-3) + 1 research (30-2) = 74 + 28 = 102; day2: 1 draft = 37.
        query = FakeAnalyticsQuery(
            action_counts_by_day=[
                DayActionCount(
                    date=date(2026, 5, 1), action_type=ActionEventType.draft, count=2
                ),
                DayActionCount(
                    date=date(2026, 5, 1), action_type=ActionEventType.research, count=1
                ),
                DayActionCount(
                    date=date(2026, 5, 2), action_type=ActionEventType.draft, count=1
                ),
            ],
        )
        result = await _make_uc(query).execute(AnalyticsRange())
        by_day = {p.date: p.minutes for p in result.time_saved.by_day}
        assert by_day[date(2026, 5, 1)] == (2 * 37) + (1 * 28)
        assert by_day[date(2026, 5, 2)] == 37
        # Returned ascending by day so the bars read left-to-right.
        assert [p.date for p in result.time_saved.by_day] == [
            date(2026, 5, 1),
            date(2026, 5, 2),
        ]

    async def test_response_rate_passed_through_with_percent(self) -> None:
        query = FakeAnalyticsQuery(response_rate=ResponseRate(replied=4, responded=3))
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.response_rate.replied == 4
        assert result.response_rate.responded == 3
        assert result.response_rate.percent == 75

    async def test_response_rate_percent_is_zero_when_none_replied(self) -> None:
        query = FakeAnalyticsQuery(response_rate=ResponseRate(replied=0, responded=0))
        result = await _make_uc(query).execute(AnalyticsRange())
        assert result.response_rate.percent == 0
