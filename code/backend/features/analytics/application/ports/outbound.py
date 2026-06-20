"""Outbound port for the analytics feature (hexagonal boundary, ADR-003).

``AnalyticsQuery`` is the read-side contract the application layer depends on; the
Postgres adapter in ``adapters/outbound/postgres`` implements it. Every method speaks
**only** domain dataclasses, scalars, and enums — never an ORM model or
``AsyncSession`` — so :class:`ComputeAnalytics` can be unit-tested against an
in-memory fake and the storage engine swapped without touching domain/application
code.

Each method takes an :class:`AnalyticsRange` and, when a bound is set, filters on the
EVENT date — ``message.sent_at::date`` for the conversation/volume metrics and
``action_event.occurred_at::date`` for the action counts — between ``date_from`` and
``date_to`` inclusive (an unset bound is not applied; FR-13 / FR-09: never
``created_at``). This is a pure read port (CQRS read side): it only aggregates, never
writes. ``@runtime_checkable`` mirrors the tracking ports so the adapter can be asserted
against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable

from features.analytics.domain.models import (
    ActionCount,
    AnalyticsRange,
    ChannelMixItem,
    DayActionCount,
    FunnelStage,
    ResponseRate,
    StatusCount,
    VolumePoint,
)


@runtime_checkable
class AnalyticsQuery(Protocol):
    """Read-side aggregates for the FR-13 dashboard, scoped by a date range."""

    async def total_conversations(self, rng: AnalyticsRange) -> int:
        """Count of conversations whose newest message event date is within the range."""
        ...

    async def volume_over_time(self, rng: AnalyticsRange) -> list[VolumePoint]:
        """Conversations per calendar day on the EVENT date (newest message
        ``sent_at``), ascending by day — never ``created_at`` (FR-13 / FR-09)."""
        ...

    async def action_counts(self, rng: AnalyticsRange) -> list[ActionCount]:
        """Count of ``action_event`` rows per ``action_type`` whose ``occurred_at``
        (the EVENT date) falls in range. The raw input to the per-action weighted
        time-saved sum; an action with no rows in range is simply absent."""
        ...

    async def action_counts_by_day(self, rng: AnalyticsRange) -> list[DayActionCount]:
        """Count of ``action_event`` rows per ``(occurred_at::date, action_type)`` in
        range — the raw input to the PER-DAY weighted time-saved series (the dashboard's
        daily bars). A day/action with no rows is simply absent."""
        ...

    async def response_rate(self, rng: AnalyticsRange) -> ResponseRate:
        """How many conversations (event-date in range) where the owner sent an outbound
        message then received a later recruiter reply — ``(replied, responded)`` (FR-13
        engagement metric)."""
        ...

    async def funnel(self, rng: AnalyticsRange) -> list[FunnelStage]:
        """For each of the seven stages, the number of conversations that EVER
        reached it (distinct conversation ids with a ``stage_event`` whose
        ``to_stage`` equals that stage), in range. All seven stages are returned in
        canonical order, with count 0 when none reached."""
        ...

    async def channel_mix(self, rng: AnalyticsRange) -> list[ChannelMixItem]:
        """Conversation count per channel within the range."""
        ...

    async def status_distribution(self, rng: AnalyticsRange) -> list[StatusCount]:
        """Conversation count per current status within the range. All three statuses
        are returned in canonical order open → snoozed → closed, with count 0 when
        none."""
        ...
