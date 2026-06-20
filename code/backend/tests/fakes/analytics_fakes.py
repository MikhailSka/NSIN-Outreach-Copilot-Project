"""In-memory fakes for the FR-13 analytics ports.

Used by the unit tests. ``FakeAnalyticsQuery`` satisfies the read-side
``AnalyticsQuery`` Protocol, returning whatever aggregates the test scripts;
``FakeActionEventRecorder`` satisfies the write-side ``ActionEventRecorder`` Protocol,
capturing every recorded action so a use-case test can assert "exactly one row of the
right type with the event date". State is plain Python attributes; nothing here touches
a database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from features.analytics.application.ports.outbound import AnalyticsQuery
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
from shared.analytics.recorder import ActionEventRecorder
from shared.db.enums import ActionEventType


class FakeAnalyticsQuery:
    """Scriptable in-memory implementation of the ``AnalyticsQuery`` Protocol.

    Records the last range each method was called with (so a test can assert the
    use-case forwards the window unchanged) and returns the canned values it was
    constructed with.
    """

    def __init__(
        self,
        *,
        total: int = 0,
        volume: list[VolumePoint] | None = None,
        funnel: list[FunnelStage] | None = None,
        channel_mix: list[ChannelMixItem] | None = None,
        status_distribution: list[StatusCount] | None = None,
        action_counts: list[ActionCount] | None = None,
        action_counts_by_day: list[DayActionCount] | None = None,
        response_rate: ResponseRate | None = None,
    ) -> None:
        self._total = total
        self._volume = volume or []
        self._funnel = funnel or []
        self._channel_mix = channel_mix or []
        self._status_distribution = status_distribution or []
        self._action_counts = action_counts or []
        self._action_counts_by_day = action_counts_by_day or []
        self._response_rate = response_rate or ResponseRate(replied=0, responded=0)
        self.last_range: AnalyticsRange | None = None

    async def total_conversations(self, rng: AnalyticsRange) -> int:
        self.last_range = rng
        return self._total

    async def volume_over_time(self, rng: AnalyticsRange) -> list[VolumePoint]:
        self.last_range = rng
        return self._volume

    async def funnel(self, rng: AnalyticsRange) -> list[FunnelStage]:
        self.last_range = rng
        return self._funnel

    async def channel_mix(self, rng: AnalyticsRange) -> list[ChannelMixItem]:
        self.last_range = rng
        return self._channel_mix

    async def status_distribution(self, rng: AnalyticsRange) -> list[StatusCount]:
        self.last_range = rng
        return self._status_distribution

    async def action_counts(self, rng: AnalyticsRange) -> list[ActionCount]:
        self.last_range = rng
        return self._action_counts

    async def action_counts_by_day(self, rng: AnalyticsRange) -> list[DayActionCount]:
        self.last_range = rng
        return self._action_counts_by_day

    async def response_rate(self, rng: AnalyticsRange) -> ResponseRate:
        self.last_range = rng
        return self._response_rate


# A compile-time check that the fake satisfies the port (mirrors the runtime
# assertions the integration adapter test makes).
_: type[AnalyticsQuery] = FakeAnalyticsQuery


@dataclass(frozen=True, slots=True)
class RecordedAction:
    """One captured ``record`` call — the args a test asserts against."""

    action_type: ActionEventType
    occurred_at: datetime
    conversation_id: UUID | None


class FakeActionEventRecorder:
    """In-memory implementation of the ``ActionEventRecorder`` Protocol.

    Appends every ``record`` call to :attr:`events` so a use-case test can assert the
    action emitted exactly one row of the right type carrying the event date. Never does
    I/O; never raises.
    """

    def __init__(self) -> None:
        self.events: list[RecordedAction] = []

    async def record(
        self,
        action_type: ActionEventType,
        occurred_at: datetime,
        conversation_id: UUID | None = None,
    ) -> None:
        self.events.append(
            RecordedAction(
                action_type=action_type,
                occurred_at=occurred_at,
                conversation_id=conversation_id,
            )
        )


class RaisingActionEventRecorder:
    """An ``ActionEventRecorder`` whose ``record`` always raises (best-effort test).

    Used to prove instrumentation is NON-FATAL (FR-13 / ADR-016): a use-case wired with
    this recorder must still complete its action and return normally — the recorder error
    is swallowed by ``record_action_safely``. :attr:`calls` counts the attempts so a test
    can confirm recording was at least attempted.
    """

    def __init__(self) -> None:
        self.calls = 0

    async def record(
        self,
        action_type: ActionEventType,
        occurred_at: datetime,
        conversation_id: UUID | None = None,
    ) -> None:
        self.calls += 1
        raise RuntimeError("recorder is down")


# Compile-time Protocol conformance check (mirrors ``FakeAnalyticsQuery`` above).
__: type[ActionEventRecorder] = FakeActionEventRecorder
___: type[ActionEventRecorder] = RaisingActionEventRecorder
