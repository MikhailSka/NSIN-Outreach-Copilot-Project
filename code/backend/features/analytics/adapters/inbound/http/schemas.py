"""Pydantic v2 response models for the FR-13 analytics API.

HTTP boundary DTOs — they never leak into the domain or application layers. Enum
fields serialize to their string values (``"email"``, ``"new"``) because the shared
enums are :class:`enum.StrEnum`; ``date`` fields serialize to ISO ``YYYY-MM-DD``
strings (Pydantic's default). ``AnalyticsResponse`` mirrors the
:class:`~features.analytics.domain.models.Analytics` read-model field-for-field.
"""

from datetime import date

from pydantic import BaseModel, Field

from shared.db.enums import ActionEventType, Channel, ConversationStage, ConversationStatus


class VolumePointResponse(BaseModel):
    """Conversations on one calendar day, bucketed by the EVENT date (ISO date)."""

    date: date
    count: int


class FunnelStageResponse(BaseModel):
    """How many conversations ever reached a stage (all seven always present)."""

    stage: ConversationStage
    count: int


class ChannelMixItemResponse(BaseModel):
    """Conversation count for one channel."""

    channel: Channel
    count: int


class StatusCountResponse(BaseModel):
    """Conversation count for one status (all three always present)."""

    status: ConversationStatus
    count: int


class ActionBreakdownItemResponse(BaseModel):
    """The per-action contribution to time-saved (count × baseline)."""

    action_type: ActionEventType
    count: int
    manual_minutes: int
    assisted_minutes: int
    minutes_saved: int


class ActionBaselineResponse(BaseModel):
    """One action's active before/after baseline (rendered on the chart, FR-13)."""

    action_type: ActionEventType
    manual_minutes: int
    assisted_minutes: int


class TimeSavedPointResponse(BaseModel):
    """Minutes the copilot saved on one calendar day (the per-day bar, ISO date)."""

    date: date
    minutes: int


class TimeSavedResponse(BaseModel):
    """Per-action weighted time-saved figure (FR-13 / ADR-016).

    ``minutes_saved`` is ``Σ over action_event of baseline.(manual − assisted)`` — it
    tracks work done, not conversation volume. ``breakdown`` is the per-action
    count + minutes, ``baselines`` the active editable map, and ``by_day`` the same honest
    minutes bucketed per calendar day (the dashboard's daily bars).
    """

    minutes_saved: int
    actions_counted: int
    breakdown: list[ActionBreakdownItemResponse] = Field(default_factory=list)
    baselines: list[ActionBaselineResponse] = Field(default_factory=list)
    by_day: list[TimeSavedPointResponse] = Field(default_factory=list)


class ResponseRateResponse(BaseModel):
    """Recruiter response rate: ``replied`` (you replied) vs ``responded`` (they replied
    back), and the rounded ``percent`` (0 when you've replied to nothing)."""

    replied: int
    responded: int
    percent: int


class AnalyticsResponse(BaseModel):
    """The full FR-13 metrics bundle for ``GET /analytics``."""

    total_conversations: int
    volume_over_time: list[VolumePointResponse] = Field(default_factory=list)
    funnel: list[FunnelStageResponse] = Field(default_factory=list)
    status_distribution: list[StatusCountResponse] = Field(default_factory=list)
    channel_mix: list[ChannelMixItemResponse] = Field(default_factory=list)
    time_saved: TimeSavedResponse
    response_rate: ResponseRateResponse
