"""Postgres adapter for :class:`AnalyticsQuery` — the FR-13 metrics read-model.

The sole SQLAlchemy-aware layer for analytics (ADR-003). It answers each port method
with a single aggregate select. Every conversation-scoped method (total, volume, funnel,
channel mix, status) scopes by the conversation's **EVENT date** — the earliest
``message.sent_at`` of its thread — NOT ``created_at`` (FR-13 / FR-09 date-provenance
fix). ``action_counts`` scopes by ``action_event.occurred_at``, the per-action event
date. So an email fetched today but dated last month lands in last month's bucket and is
excluded from "today" (FR-13 acceptance), and importing 100 newsletters no longer inflates
"now".

Design notes:
* **Conversation event date.** A conversation has no single event date of its own, so we
  derive it as ``MIN(message.sent_at)`` over its thread (the ``_conv_event_day`` CTE).
  This is when the opportunity first appeared by real-world date — a back-imported month-
  old thread therefore buckets in its real month. A conversation with no messages is
  excluded from the date-scoped metrics (it has no event date to bucket on); in practice
  every conversation is created with a first message (``CreateConversation``).
* **Volume over time** counts conversations per calendar day on that event date.
* **Funnel counts historical transitions** (FR-13 business rule): the count for a stage
  is the number of DISTINCT conversations with a ``stage_event`` of that ``to_stage``,
  scoped to conversations whose event date is in range. All seven stages always returned
  in canonical order (count 0 when none reached).
* **Status distribution** counts conversations grouped by their current ``status``; all
  three statuses always returned in canonical order open → snoozed → closed.

Mirrors the other read adapters (``conversation_query``): ``flush``-free reads, plain
scalars/enums/domain dataclasses out — no ORM rows leak past this layer.
"""

from sqlalchemy import ColumnElement, Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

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
from shared.db.enums import ConversationStage, ConversationStatus, Direction
from shared.db.models.action_event import ActionEvent as ActionEventRow
from shared.db.models.history import StageEvent as StageEventRow
from shared.db.models.pipeline import Conversation as ConversationRow
from shared.db.models.pipeline import Message as MessageRow

# Canonical funnel order (FR-10 stage progression). The funnel always returns every
# stage in this order so the dashboard can render drop-off between neighbours.
_FUNNEL_ORDER: tuple[ConversationStage, ...] = (
    ConversationStage.new,
    ConversationStage.researching,
    ConversationStage.replied,
    ConversationStage.in_conversation,
    ConversationStage.interview,
    ConversationStage.offer,
    ConversationStage.closed,
)

# Canonical status order. The status distribution always returns every status in
# this order (count 0 when none), so the use-case and UI never special-case a
# missing bucket.
_STATUS_ORDER: tuple[ConversationStatus, ...] = (
    ConversationStatus.open,
    ConversationStatus.snoozed,
    ConversationStatus.closed,
)


class PostgresAnalyticsQuery:
    """Implements ``...ports.outbound.AnalyticsQuery`` for the FR-13 dashboard."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # --- conversation EVENT date (MIN message.sent_at) ---------------------

    def _conv_event_day_subquery(self):  # noqa: ANN202 - SQLAlchemy subquery
        """Per-conversation EVENT day = ``MIN(message.sent_at)::date`` (FR-13/FR-09).

        A scalar subquery mapping each conversation id to the calendar day of its
        earliest message — the real-world date the opportunity first appeared, used for
        every conversation-scoped bucket/filter instead of ``created_at``.
        """
        return (
            select(
                MessageRow.conversation_id.label("conversation_id"),
                func.date(func.min(MessageRow.sent_at)).label("event_day"),
            )
            .where(MessageRow.conversation_id.is_not(None))
            .group_by(MessageRow.conversation_id)
            .subquery()
        )

    @staticmethod
    def _apply_day_range(
        stmt: Select, day_col: ColumnElement[object], rng: AnalyticsRange
    ) -> Select:
        """AND the inclusive date window onto ``stmt`` over ``day_col`` (a ::date col).

        Unset bounds are skipped; both bounds are inclusive so ``date_to`` covers the
        whole final day regardless of time-of-day.
        """
        if rng.date_from is not None:
            stmt = stmt.where(day_col >= rng.date_from)
        if rng.date_to is not None:
            stmt = stmt.where(day_col <= rng.date_to)
        return stmt

    async def total_conversations(self, rng: AnalyticsRange) -> int:
        events = self._conv_event_day_subquery()
        stmt = (
            select(func.count())
            .select_from(ConversationRow)
            .join(events, events.c.conversation_id == ConversationRow.id)
        )
        stmt = self._apply_day_range(stmt, events.c.event_day, rng)
        return await self._session.scalar(stmt) or 0

    async def volume_over_time(self, rng: AnalyticsRange) -> list[VolumePoint]:
        events = self._conv_event_day_subquery()
        day = events.c.event_day.label("day")
        stmt = (
            select(day, func.count().label("count"))
            .select_from(ConversationRow)
            .join(events, events.c.conversation_id == ConversationRow.id)
            .group_by(day)
            .order_by(day)
        )
        stmt = self._apply_day_range(stmt, events.c.event_day, rng)
        result = await self._session.execute(stmt)
        # ``.mappings()`` + key access (not ``row.count``): a ``Row`` exposes a
        # built-in ``.count()`` method, so attribute access on a ``count`` label is
        # ambiguous. Same convention as ``conversation_query``.
        return [
            VolumePoint(date=row["day"], count=row["count"])
            for row in result.mappings().all()
        ]

    async def action_counts(self, rng: AnalyticsRange) -> list[ActionCount]:
        """Count ``action_event`` rows per ``action_type``, scoped by ``occurred_at``.

        The raw input to the per-action weighted time-saved sum (ADR-016). Bucketing is
        on the EVENT date ``occurred_at::date`` (a backdated import counts in its real
        period). Only action types with rows in range are returned; the use-case maps the
        full baseline catalogue, so absent actions simply contribute 0.

        Only events still tied to a LIVE conversation count: ``action_event`` keeps its
        row when the conversation is deleted (``ON DELETE SET NULL``, so the ledger
        survives for audit), but time-saved must not credit work whose conversation the
        user removed — otherwise the dashboard shows minutes for nothing while Analytics
        (gated on conversations) reads empty. The same filter drops pre-conversation
        import/triage events (NULL by design), which are weight-0 anyway.
        """
        occurred_day = func.date(ActionEventRow.occurred_at)
        stmt = (
            select(
                ActionEventRow.action_type.label("action_type"),
                func.count().label("count"),
            )
            .select_from(ActionEventRow)
            .where(ActionEventRow.conversation_id.isnot(None))
            .group_by(ActionEventRow.action_type)
        )
        stmt = self._apply_day_range(stmt, occurred_day, rng)
        result = await self._session.execute(stmt)
        return [
            ActionCount(action_type=row["action_type"], count=row["count"])
            for row in result.mappings().all()
        ]

    async def action_counts_by_day(self, rng: AnalyticsRange) -> list[DayActionCount]:
        """Count ``action_event`` rows per ``(occurred_at::date, action_type)`` in range.

        The PER-DAY companion to ``action_counts`` — the use-case weights each (day,
        action) by its baseline to build the daily time-saved bars. Mirrors
        ``action_counts``' live-conversation filter so the per-day bars and the headline
        total reconcile.
        """
        occurred_day = func.date(ActionEventRow.occurred_at)
        stmt = (
            select(
                occurred_day.label("day"),
                ActionEventRow.action_type.label("action_type"),
                func.count().label("count"),
            )
            .select_from(ActionEventRow)
            .where(ActionEventRow.conversation_id.isnot(None))
            .group_by(occurred_day, ActionEventRow.action_type)
        )
        stmt = self._apply_day_range(stmt, occurred_day, rng)
        result = await self._session.execute(stmt)
        return [
            DayActionCount(
                date=row["day"], action_type=row["action_type"], count=row["count"]
            )
            for row in result.mappings().all()
        ]

    async def response_rate(self, rng: AnalyticsRange) -> ResponseRate:
        """``(replied, responded)`` over conversations whose event date is in range.

        ``replied`` = conversations where the owner sent ≥1 OUTBOUND message;
        ``responded`` = those that ALSO have an inbound (recruiter) message dated after the
        owner's FIRST outbound — i.e. the recruiter actually replied back. Scoped, like the
        other conversation metrics, by the conversation's event date (MIN message.sent_at).
        """
        events = self._conv_event_day_subquery()
        # One row per conversation the owner has replied to, with the first reply's time.
        first_out = (
            select(
                MessageRow.conversation_id.label("conversation_id"),
                func.min(MessageRow.sent_at).label("first_out"),
            )
            .where(MessageRow.direction == Direction.outbound)
            .group_by(MessageRow.conversation_id)
            .subquery()
        )
        base = (
            select(first_out.c.conversation_id)
            .select_from(first_out)
            .join(events, events.c.conversation_id == first_out.c.conversation_id)
        )
        replied = (
            await self._session.scalar(
                select(func.count()).select_from(
                    self._apply_day_range(base, events.c.event_day, rng).subquery()
                )
            )
            or 0
        )
        responded_base = base.where(
            exists(
                select(1)
                .select_from(MessageRow)
                .where(
                    MessageRow.conversation_id == first_out.c.conversation_id,
                    MessageRow.direction == Direction.inbound,
                    MessageRow.sent_at > first_out.c.first_out,
                )
            )
        )
        responded = (
            await self._session.scalar(
                select(func.count()).select_from(
                    self._apply_day_range(responded_base, events.c.event_day, rng).subquery()
                )
            )
            or 0
        )
        return ResponseRate(replied=replied, responded=responded)

    async def funnel(self, rng: AnalyticsRange) -> list[FunnelStage]:
        # Distinct conversations that EVER reached each stage, scoped to conversations
        # whose EVENT date (MIN message.sent_at) is in range. Join stage_events →
        # conversations → the event-day subquery so the date window filters on the
        # event date, not created_at.
        events = self._conv_event_day_subquery()
        stmt = (
            select(
                StageEventRow.to_stage.label("stage"),
                func.count(func.distinct(StageEventRow.conversation_id)).label("count"),
            )
            .select_from(StageEventRow)
            .join(ConversationRow, ConversationRow.id == StageEventRow.conversation_id)
            .join(events, events.c.conversation_id == ConversationRow.id)
            .group_by(StageEventRow.to_stage)
        )
        stmt = self._apply_day_range(stmt, events.c.event_day, rng)
        result = await self._session.execute(stmt)
        counts: dict[ConversationStage, int] = {
            row["stage"]: row["count"] for row in result.mappings().all()
        }
        # Always emit all seven stages in canonical order (0 when none reached).
        return [
            FunnelStage(stage=stage, count=counts.get(stage, 0)) for stage in _FUNNEL_ORDER
        ]

    async def channel_mix(self, rng: AnalyticsRange) -> list[ChannelMixItem]:
        events = self._conv_event_day_subquery()
        stmt = (
            select(
                ConversationRow.channel.label("channel"),
                func.count().label("count"),
            )
            .select_from(ConversationRow)
            .join(events, events.c.conversation_id == ConversationRow.id)
            .group_by(ConversationRow.channel)
            .order_by(ConversationRow.channel)
        )
        stmt = self._apply_day_range(stmt, events.c.event_day, rng)
        result = await self._session.execute(stmt)
        return [
            ChannelMixItem(channel=row["channel"], count=row["count"])
            for row in result.mappings().all()
        ]

    async def status_distribution(self, rng: AnalyticsRange) -> list[StatusCount]:
        events = self._conv_event_day_subquery()
        stmt = (
            select(
                ConversationRow.status.label("status"),
                func.count().label("count"),
            )
            .select_from(ConversationRow)
            .join(events, events.c.conversation_id == ConversationRow.id)
            .group_by(ConversationRow.status)
        )
        stmt = self._apply_day_range(stmt, events.c.event_day, rng)
        result = await self._session.execute(stmt)
        counts: dict[ConversationStatus, int] = {
            row["status"]: row["count"] for row in result.mappings().all()
        }
        # Always emit all three statuses in canonical order (0 when none).
        return [
            StatusCount(status=status, count=counts.get(status, 0))
            for status in _STATUS_ORDER
        ]
