"""ComputeAnalytics use case (FR-13 / ADR-016).

Assembles the dashboard metrics bundle from the raw aggregates of the
:class:`AnalyticsQuery` port and the per-action before/after baseline map. The only
arithmetic it owns is the ``time_saved`` figure — now a **per-action weighted sum** over
the ``action_event`` log, not the old volume-scaled product; everything else (volume,
funnel, status distribution, channel mix) is a pass-through of the port's aggregates.

``time_saved.minutes_saved = Σ over action_event in range of baseline[action_type].per_unit``
where ``per_unit = max(manual − assisted, 0)``. So the figure tracks **work actually
done** (the row count is the work), not how many conversations were swept in — the fix
ADR-016 records. An action whose baseline is absent is counted at **zero** weight (never
an exception, FR-13 error rule), and an empty range yields ``0`` minutes with no
divide-by-zero.

Pure orchestration — depends only on the outbound port and an immutable baseline map, so
it is unit-tested against an in-memory fake.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from features.analytics.application.ports.outbound import AnalyticsQuery
from features.analytics.domain.models import (
    ActionBaseline,
    ActionBreakdownItem,
    ActionCount,
    Analytics,
    AnalyticsRange,
    DayActionCount,
    TimeSaved,
    TimeSavedPoint,
)
from shared.db.enums import ActionEventType


class ComputeAnalytics:
    """Compute the FR-13 metrics for a date range from stored data only."""

    def __init__(
        self,
        query: AnalyticsQuery,
        baselines: Mapping[ActionEventType, tuple[int, int]],
    ) -> None:
        self._query = query
        # The active per-action (manual, assisted) map (defaults + env overrides),
        # injected by the composition root so the weights stay editable config (FR-13).
        self._baselines: dict[ActionEventType, tuple[int, int]] = dict(baselines)

    async def execute(self, rng: AnalyticsRange) -> Analytics:
        total = await self._query.total_conversations(rng)
        volume = await self._query.volume_over_time(rng)
        funnel = await self._query.funnel(rng)
        channel_mix = await self._query.channel_mix(rng)
        status_distribution = await self._query.status_distribution(rng)
        action_counts = await self._query.action_counts(rng)
        day_counts = await self._query.action_counts_by_day(rng)
        response_rate = await self._query.response_rate(rng)

        return Analytics(
            total_conversations=total,
            volume_over_time=volume,
            funnel=funnel,
            status_distribution=status_distribution,
            channel_mix=channel_mix,
            time_saved=self._compute_time_saved(action_counts, day_counts),
            response_rate=response_rate,
        )

    def _compute_time_saved(
        self,
        action_counts: Sequence[ActionCount],
        day_counts: Sequence[DayActionCount],
    ) -> TimeSaved:
        """Sum ``count × per_unit`` over the action counts; build breakdown + map.

        Each action's ``per_unit`` is floored at 0 (a misconfigured ``assisted > manual``
        never yields negatives). An action whose ``action_type`` has no baseline entry is
        counted at **zero** weight — it still appears in the breakdown (count intact,
        ``minutes_saved = 0``) so a missing baseline is visible, never an exception
        (FR-13 error rule). With no rows the sum is ``0`` (no divide-by-zero).
        """
        breakdown: list[ActionBreakdownItem] = []
        total_minutes = 0
        total_actions = 0
        for entry in action_counts:
            manual, assisted, per_unit = self._weight(entry.action_type)
            minutes = per_unit * entry.count
            total_minutes += minutes
            total_actions += entry.count
            breakdown.append(
                ActionBreakdownItem(
                    action_type=entry.action_type,
                    count=entry.count,
                    manual_minutes=manual,
                    assisted_minutes=assisted,
                    minutes_saved=minutes,
                )
            )

        return TimeSaved(
            minutes_saved=total_minutes,
            actions_counted=total_actions,
            breakdown=breakdown,
            baselines=self._baseline_map(),
            by_day=self._time_saved_by_day(day_counts),
        )

    def _time_saved_by_day(
        self, day_counts: Sequence[DayActionCount]
    ) -> list[TimeSavedPoint]:
        """Weight the per-(day, action) counts by baseline into per-day minutes saved.

        Same honest per-unit weight as the headline total (``max(manual − assisted, 0)``),
        summed within each calendar day; returned ascending by day so the dashboard's bars
        read left-to-right.
        """
        per_day: dict[date, int] = {}
        for entry in day_counts:
            _, _, per_unit = self._weight(entry.action_type)
            per_day[entry.date] = per_day.get(entry.date, 0) + per_unit * entry.count
        return [TimeSavedPoint(date=day, minutes=mins) for day, mins in sorted(per_day.items())]

    def _weight(self, action_type: ActionEventType) -> tuple[int, int, int]:
        """Resolve one action's ``(manual, assisted, per_unit)`` minutes (FR-13).

        ``per_unit = max(manual − assisted, 0)`` is the ONE definition of "honest minutes
        saved per occurrence" — floored so a misconfigured ``assisted > manual`` never goes
        negative — that BOTH the headline total and the per-day series weight by, so the
        weighting/flooring policy lives in a single place. A missing baseline resolves to
        ``(0, 0, 0)`` (counted, never an exception — FR-13 error rule)."""
        manual, assisted = self._baselines.get(action_type, (0, 0))
        return manual, assisted, max(manual - assisted, 0)

    def _baseline_map(self) -> list[ActionBaseline]:
        """The ACTIVE per-action baseline map, in canonical catalogue order (FR-13).

        Every catalogued action is emitted (in :class:`ActionEventType` declaration
        order) so the chart always renders the full editable map, even for actions with
        no rows in this range.
        """
        return [
            ActionBaseline(
                action_type=action,
                manual_minutes=self._baselines.get(action, (0, 0))[0],
                assisted_minutes=self._baselines.get(action, (0, 0))[1],
            )
            for action in ActionEventType
        ]
