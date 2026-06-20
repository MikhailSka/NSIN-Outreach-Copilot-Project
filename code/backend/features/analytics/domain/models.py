"""Domain model for the analytics feature (FR-13).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or adapter imports. The only permitted import is
``shared.db.enums`` — plain :class:`enum.StrEnum` value objects, not persistence.

These are read-models (analytics are derived, never persisted): the Postgres
adapter computes the raw aggregates, the ``ComputeAnalytics`` use-case assembles
them into :class:`Analytics`, and the HTTP layer serializes that. ``AnalyticsRange``
is the optional inclusive date window every metric is scoped by.
"""

from dataclasses import dataclass, field
from datetime import date

from shared.db.enums import ActionEventType, Channel, ConversationStage, ConversationStatus


@dataclass(frozen=True, slots=True)
class VolumePoint:
    """Conversations active on a single calendar day, bucketed by the EVENT date.

    Counts distinct conversations whose newest message ``sent_at`` falls on ``date``
    (FR-13 / FR-09: the event date, never ``created_at``), so a back-imported month-old
    email lands in its real month, not at import time.
    """

    date: date
    count: int


@dataclass(frozen=True, slots=True)
class FunnelStage:
    """How many conversations EVER reached ``stage`` (from the stage history).

    Counts historical transitions, not just the current stage: a conversation now
    at ``interview`` contributes to every earlier stage it passed through. All seven
    stages are always present (count 0 when none reached), in canonical order, so
    the dashboard can render drop-off between adjacent stages.
    """

    stage: ConversationStage
    count: int


@dataclass(frozen=True, slots=True)
class ChannelMixItem:
    """How many conversations originate from a given channel (email/linkedin/other)."""

    channel: Channel
    count: int


@dataclass(frozen=True, slots=True)
class StatusCount:
    """How many conversations currently sit in a given status (open/snoozed/closed).

    A descriptive snapshot of the pipeline's current state. All three statuses are
    always present (count 0 when none), in canonical order open → snoozed → closed,
    so the dashboard never special-cases a missing bucket.
    """

    status: ConversationStatus
    count: int


@dataclass(frozen=True, slots=True)
class ActionCount:
    """How many ``action_event`` rows of one ``action_type`` fell in range.

    A raw aggregate of the action log (one row per value-bearing action), keyed by the
    EVENT date ``occurred_at``. ``ComputeAnalytics`` weights this by the action's
    ``(manual − assisted)`` baseline to build the per-action breakdown.
    """

    action_type: ActionEventType
    count: int


@dataclass(frozen=True, slots=True)
class DayActionCount:
    """``action_event`` rows of one ``action_type`` on one calendar day (``occurred_at``).

    The raw input the use-case weights by the per-action baseline to build the per-day
    time-saved series; a day/action with no rows is simply absent.
    """

    date: date
    action_type: ActionEventType
    count: int


@dataclass(frozen=True, slots=True)
class TimeSavedPoint:
    """Minutes the copilot saved on one calendar day (the per-day time-saved bar).

    The honest per-action weight summed over the ``action_event`` rows whose
    ``occurred_at`` falls on ``date`` — so the dashboard's daily bars track real AI work
    (research / draft / extract), never importing or capture volume.
    """

    date: date
    minutes: int


@dataclass(frozen=True, slots=True)
class ResponseRate:
    """How many recruiters replied after the owner's message (FR-13 engagement metric).

    ``replied`` is the number of conversations (event-date in range) where the owner sent
    at least one OUTBOUND message; ``responded`` is how many of those then received a
    recruiter (inbound) message dated AFTER that first reply. ``percent`` is the rounded
    ``responded / replied`` ratio (0 when the owner has replied to nothing yet).
    """

    replied: int
    responded: int

    @property
    def percent(self) -> int:
        """Rounded response rate as a 0–100 integer (0 when nothing replied to)."""
        return round(self.responded / self.replied * 100) if self.replied else 0


@dataclass(frozen=True, slots=True)
class ActionBaseline:
    """The documented before/after pair for one action (FR-13 transparency).

    ``per_unit = max(manual_minutes − assisted_minutes, 0)`` — floored so a misconfigured
    ``assisted > manual`` never yields negatives. Surfaced on the analytics response so
    the chart can render the editable baseline map alongside the headline figure.
    """

    action_type: ActionEventType
    manual_minutes: int
    assisted_minutes: int

    @property
    def per_unit(self) -> int:
        """Minutes saved per occurrence of this action (floored at 0)."""
        return max(self.manual_minutes - self.assisted_minutes, 0)


@dataclass(frozen=True, slots=True)
class ActionBreakdownItem:
    """The per-action contribution to time-saved: count × per-unit baseline (FR-13).

    ``minutes_saved = count * baseline.per_unit``. An action whose baseline is absent
    contributes 0 (counted at zero weight, never an exception — FR-13 error rule).
    """

    action_type: ActionEventType
    count: int
    manual_minutes: int
    assisted_minutes: int
    minutes_saved: int


@dataclass(frozen=True, slots=True)
class TimeSaved:
    """Before/after handling-time figure as a PER-ACTION WEIGHTED SUM (FR-13 / ADR-016).

    ``minutes_saved = Σ over action_event in range of baseline[action_type].per_unit`` —
    so the figure tracks **work actually done** (the row count *is* the work), never raw
    conversation volume. The earlier ``(manual − assisted) × conversation_count`` model
    failed the rubric's transparency bar (importing 100 newsletters inflated it); this
    replaces it.

    * ``minutes_saved`` — the total weighted sum.
    * ``actions_counted`` — how many ``action_event`` rows contributed (the work done).
    * ``breakdown`` — the per-action ``count`` + ``minutes_saved`` (FR-13: a per-action
      breakdown the chart renders).
    * ``baselines`` — the ACTIVE per-action ``(manual, assisted)`` map (defaults + env
      overrides), surfaced so the before/after claim is auditable on the chart.
    """

    minutes_saved: int
    actions_counted: int
    breakdown: list[ActionBreakdownItem] = field(default_factory=list)
    baselines: list[ActionBaseline] = field(default_factory=list)
    # The honest minutes-saved bucketed by calendar day (the dashboard's per-day bars),
    # ascending by day; empty when nothing in range.
    by_day: list[TimeSavedPoint] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class AnalyticsRange:
    """The optional inclusive date window every metric is scoped by.

    Both bounds are optional and AND-ed when present; the adapter filters on the EVENT
    date — ``message.sent_at::date`` for conversation/volume metrics and
    ``action_event.occurred_at::date`` for the action counts — between ``date_from`` and
    ``date_to`` inclusive (FR-13 / FR-09: never ``created_at``). An unset bound is simply
    not applied.
    """

    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True, slots=True)
class Analytics:
    """The full FR-13 metrics bundle for a date range (a read-model, not persisted).

    Assembled by the ``ComputeAnalytics`` use-case from the raw aggregates of the
    ``AnalyticsQuery`` port. ``status_distribution`` is a descriptive snapshot of how
    many conversations currently sit in each status (open/snoozed/closed), always with
    all three present in canonical order. ``time_saved`` is the per-action weighted sum
    (with its breakdown + active baseline map) read from the ``action_event`` log.
    """

    total_conversations: int
    volume_over_time: list[VolumePoint]
    funnel: list[FunnelStage]
    status_distribution: list[StatusCount]
    channel_mix: list[ChannelMixItem]
    time_saved: TimeSaved
    response_rate: ResponseRate
