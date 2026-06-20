"""HTTP router for the FR-13 analytics API (ADR-003 inbound adapter).

Thin transport layer: it reads the optional ``date_from`` / ``date_to`` query params,
resolves :class:`ComputeAnalytics` from the composition root (passing the
request-scoped ``AsyncSession`` from ``get_session``), and maps the domain
:class:`Analytics` read-model to its response DTO. All metrics derive from stored
data only (FR-13) — no external calls — and an empty range simply yields zeroed
metrics, never an error.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_compute_analytics
from features.analytics.adapters.inbound.http.schemas import (
    ActionBaselineResponse,
    ActionBreakdownItemResponse,
    AnalyticsResponse,
    ChannelMixItemResponse,
    FunnelStageResponse,
    ResponseRateResponse,
    StatusCountResponse,
    TimeSavedPointResponse,
    TimeSavedResponse,
    VolumePointResponse,
)
from features.analytics.domain.models import Analytics, AnalyticsRange
from shared.db.engine import get_session

router = APIRouter(tags=["analytics"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _analytics_response(analytics: Analytics) -> AnalyticsResponse:
    return AnalyticsResponse(
        total_conversations=analytics.total_conversations,
        volume_over_time=[
            VolumePointResponse(date=point.date, count=point.count)
            for point in analytics.volume_over_time
        ],
        funnel=[
            FunnelStageResponse(stage=stage.stage, count=stage.count)
            for stage in analytics.funnel
        ],
        status_distribution=[
            StatusCountResponse(status=item.status, count=item.count)
            for item in analytics.status_distribution
        ],
        channel_mix=[
            ChannelMixItemResponse(channel=item.channel, count=item.count)
            for item in analytics.channel_mix
        ],
        time_saved=TimeSavedResponse(
            minutes_saved=analytics.time_saved.minutes_saved,
            actions_counted=analytics.time_saved.actions_counted,
            breakdown=[
                ActionBreakdownItemResponse(
                    action_type=item.action_type,
                    count=item.count,
                    manual_minutes=item.manual_minutes,
                    assisted_minutes=item.assisted_minutes,
                    minutes_saved=item.minutes_saved,
                )
                for item in analytics.time_saved.breakdown
            ],
            baselines=[
                ActionBaselineResponse(
                    action_type=b.action_type,
                    manual_minutes=b.manual_minutes,
                    assisted_minutes=b.assisted_minutes,
                )
                for b in analytics.time_saved.baselines
            ],
            by_day=[
                TimeSavedPointResponse(date=point.date, minutes=point.minutes)
                for point in analytics.time_saved.by_day
            ],
        ),
        response_rate=ResponseRateResponse(
            replied=analytics.response_rate.replied,
            responded=analytics.response_rate.responded,
            percent=analytics.response_rate.percent,
        ),
    )


@router.get("/analytics", response_model=AnalyticsResponse)
async def get_analytics(
    session: SessionDep,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> AnalyticsResponse:
    """Compute the FR-13 pipeline metrics from stored data only.

    Returns volume over time, the stage funnel (all seven stages with reached
    counts), the status distribution (all three statuses with current counts),
    channel mix, and the before/after time-saved figure. ``date_from`` / ``date_to``
    (both optional, ISO ``YYYY-MM-DD``) scope every metric to an inclusive window; an
    empty window yields zeroed metrics, never an error."""
    rng = AnalyticsRange(date_from=date_from, date_to=date_to)
    analytics = await make_compute_analytics(session).execute(rng)
    return _analytics_response(analytics)
