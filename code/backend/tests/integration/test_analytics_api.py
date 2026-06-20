"""Integration tests for the FR-13 ``GET /analytics`` endpoint.

Uses the ``api_client`` + ``db_session`` fixtures: each test runs inside a
rolled-back transaction so the rows seeded here never bleed into other tests.

The fixture seeds four conversations across channels and stages via the real
``CreateConversation`` + ``ChangeStage`` use-cases (so the ``stage_events`` rows the
funnel reads are produced exactly as production writes them), then drives one to
``offer`` and one to ``closed``/``won`` so the funnel and status distribution have
signal (closing a conversation also flips its status to ``closed``). The endpoint is
exercised for the totals, channel mix, funnel reached-counts, status distribution,
the before/after time-saved figure, and an empty future date range.

Seeding cannot control the historical ``created_at`` (the DB stamps "now"), so the
volume-over-time assertion checks that the per-day buckets SUM to the total rather
than asserting specific dates.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.adapters.outbound.postgres.contact_repository import (
    PostgresContactRepository,
)
from features.tracking.adapters.outbound.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from features.tracking.adapters.outbound.postgres.message_repository import (
    PostgresMessageRepository,
)
from features.tracking.adapters.outbound.postgres.stage_event_repository import (
    PostgresStageEventRepository,
)
from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact, Message
from shared.analytics.adapters.postgres_recorder import PostgresActionEventRecorder
from shared.db.enums import (
    ActionEventType,
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)

# The canonical seven stages, in funnel order.
_ALL_STAGES = [
    "new",
    "researching",
    "replied",
    "in_conversation",
    "interview",
    "offer",
    "closed",
]


class SeededPipeline:
    """The ids of the four seeded conversations, for assertions."""

    def __init__(self) -> None:
        self.interview_id: str = ""  # email, walked new→…→interview
        self.offer_id: str = ""  # linkedin, walked new→…→offer
        self.won_id: str = ""  # email, walked new→…→closed (+won)
        self.new_id: str = ""  # other channel, stays at new


def _make_use_cases(
    session: AsyncSession,
) -> tuple[CreateConversation, ChangeStage, PostgresConversationRepository]:
    contacts = PostgresContactRepository(session)
    conversations = PostgresConversationRepository(session)
    messages = PostgresMessageRepository(session)
    stage_events = PostgresStageEventRepository(session)
    create = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    change = ChangeStage(conversations=conversations, stage_events=stage_events)
    return create, change, conversations


async def _create(
    create: CreateConversation,
    *,
    company: str,
    channel: Channel,
    email: str,
    sent_at: datetime = _NOW,
) -> uuid.UUID:
    conv = await create.execute(
        contact=Contact(name=f"{company} Recruiter", email=email),
        channel=channel,
        body=f"Hi Mikhail, {company} has a role for you.",
        sent_at=sent_at,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company=company,
        role_title="Engineer",
    )
    assert conv.id is not None
    return conv.id


async def _walk(
    change: ChangeStage,
    conversation_id: uuid.UUID,
    stages: list[ConversationStage],
    *,
    outcome: ConversationOutcome | None = None,
) -> None:
    """Move a conversation through ``stages`` in order, recording a stage_event each
    step. ``outcome`` is supplied on the closing transition."""
    for stage in stages:
        await change.execute(
            conversation_id=conversation_id,
            to_stage=stage,
            outcome=outcome if stage is ConversationStage.closed else None,
        )


async def _seed(session: AsyncSession) -> SeededPipeline:
    create, change, conversations = _make_use_cases(session)
    seeded = SeededPipeline()

    # Each conversation starts at 'new' (CreateConversation writes the None→new event).
    seeded.interview_id_uuid = await _create(
        create, company="Globex", channel=Channel.email, email="globex@talent.example"
    )
    seeded.offer_id_uuid = await _create(
        create, company="Initech", channel=Channel.linkedin, email="initech@talent.example"
    )
    seeded.won_id_uuid = await _create(
        create, company="Acme", channel=Channel.email, email="acme@talent.example"
    )
    seeded.new_id_uuid = await _create(
        create, company="Umbrella", channel=Channel.other, email="umbrella@talent.example"
    )
    seeded.interview_id = str(seeded.interview_id_uuid)
    seeded.offer_id = str(seeded.offer_id_uuid)
    seeded.won_id = str(seeded.won_id_uuid)
    seeded.new_id = str(seeded.new_id_uuid)

    # Globex: walk up to interview.
    await _walk(
        change,
        seeded.interview_id_uuid,
        [
            ConversationStage.researching,
            ConversationStage.replied,
            ConversationStage.in_conversation,
            ConversationStage.interview,
        ],
    )
    # Initech: walk up to offer.
    await _walk(
        change,
        seeded.offer_id_uuid,
        [
            ConversationStage.researching,
            ConversationStage.replied,
            ConversationStage.in_conversation,
            ConversationStage.interview,
            ConversationStage.offer,
        ],
    )
    # Acme: walk through offer to closed/won.
    await _walk(
        change,
        seeded.won_id_uuid,
        [
            ConversationStage.researching,
            ConversationStage.replied,
            ConversationStage.in_conversation,
            ConversationStage.interview,
            ConversationStage.offer,
            ConversationStage.closed,
        ],
        outcome=ConversationOutcome.won,
    )
    # Umbrella stays at 'new'.

    # Stage transitions never touch `status` (it defaults to 'open'); set distinct
    # statuses directly so the status distribution has signal across the spectrum.
    # Result: open=2 (Acme, Umbrella), snoozed=1 (Globex), closed=1 (Initech).
    globex = await conversations.get(seeded.interview_id_uuid)
    assert globex is not None
    await conversations.update(replace(globex, status=ConversationStatus.snoozed))
    initech = await conversations.get(seeded.offer_id_uuid)
    assert initech is not None
    await conversations.update(replace(initech, status=ConversationStatus.closed))

    await session.flush()
    return seeded


def _channel_counts(channel_mix: list[dict]) -> dict[str, int]:
    return {item["channel"]: item["count"] for item in channel_mix}


def _funnel_counts(funnel: list[dict]) -> dict[str, int]:
    return {item["stage"]: item["count"] for item in funnel}


def _status_counts(status_distribution: list[dict]) -> dict[str, int]:
    return {item["status"]: item["count"] for item in status_distribution}


# ---------------------------------------------------------------------------
# Status + totals
# ---------------------------------------------------------------------------


class TestAnalyticsBasics:
    async def test_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        response = await api_client.get("/analytics")
        assert response.status_code == 200

    async def test_total_conversations_matches(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        assert data["total_conversations"] == 4


# ---------------------------------------------------------------------------
# Channel mix
# ---------------------------------------------------------------------------


class TestChannelMix:
    async def test_channel_mix_proportions_match(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        counts = _channel_counts(data["channel_mix"])
        # 2 email (Globex, Acme), 1 linkedin (Initech), 1 other (Umbrella).
        assert counts.get("email") == 2
        assert counts.get("linkedin") == 1
        assert counts.get("other") == 1

    async def test_channel_mix_sums_to_total(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        total_in_mix = sum(item["count"] for item in data["channel_mix"])
        assert total_in_mix == data["total_conversations"]


# ---------------------------------------------------------------------------
# Funnel
# ---------------------------------------------------------------------------


class TestFunnel:
    async def test_funnel_has_all_seven_stages_in_order(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        stages = [item["stage"] for item in data["funnel"]]
        assert stages == _ALL_STAGES

    async def test_funnel_reached_counts(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        counts = _funnel_counts(data["funnel"])
        # All four reached 'new'. Three were walked through researching…interview
        # (Globex, Initech, Acme). Two reached 'offer' (Initech, Acme). One reached
        # 'closed' (Acme). Umbrella never left 'new'.
        assert counts["new"] == 4
        assert counts["researching"] == 3
        assert counts["replied"] == 3
        assert counts["in_conversation"] == 3
        assert counts["interview"] == 3
        assert counts["offer"] == 2
        assert counts["closed"] == 1


# ---------------------------------------------------------------------------
# Status distribution
# ---------------------------------------------------------------------------

# The three statuses, in canonical order open → snoozed → closed.
_ALL_STATUSES = ["open", "snoozed", "closed"]


class TestStatusDistribution:
    async def test_has_all_three_statuses_in_order(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        statuses = [item["status"] for item in data["status_distribution"]]
        assert statuses == _ALL_STATUSES

    async def test_counts_match_seeded_statuses(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        counts = _status_counts(data["status_distribution"])
        # Seeded: open=2 (Acme, Umbrella), snoozed=1 (Globex), closed=1 (Initech).
        assert counts == {"open": 2, "snoozed": 1, "closed": 1}

    async def test_counts_sum_to_total(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        summed = sum(item["count"] for item in data["status_distribution"])
        assert summed == data["total_conversations"]


# ---------------------------------------------------------------------------
# Time saved (per-action weighted sum — item 3 / ADR-016)
# ---------------------------------------------------------------------------


async def _seed_actions(
    session: AsyncSession,
    counts: dict[ActionEventType, int],
    *,
    occurred_at: datetime = _NOW,
    conversation_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Append ``counts[action]`` ``action_event`` rows via the real recorder, ATTACHED to
    a live conversation. Returns the conversation id used.

    Uses :class:`PostgresActionEventRecorder` (the production write path) so the rows are
    written exactly as instrumentation writes them. Time-saved credits ONLY events tied to
    an existing conversation (a removed conversation's events are deliberately dropped, so
    the dashboard never shows minutes for vanished work), so the batch must hang off a real
    row — when no ``conversation_id`` is given a throwaway conversation is created as its
    home. ``occurred_at`` is the shared event date for the batch.
    """
    if conversation_id is None:
        create, _change, _conversations = _make_use_cases(session)
        conversation_id = await _create(
            create,
            company="Metrics Co",
            channel=Channel.email,
            email="metrics@talent.example",
        )
    recorder = PostgresActionEventRecorder(session)
    for action, n in counts.items():
        for _ in range(n):
            await recorder.record(action, occurred_at, conversation_id)
    await session.flush()
    return conversation_id


class TestTimeSaved:
    async def test_minutes_saved_is_per_action_weighted_sum(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # CONTRACT CHANGE (item 3): time-saved is Σ over action_event of (manual −
        # assisted) per action_type — NOT the old (manual − assisted) × conversation
        # count. Honest defaults: 2 extracts (1-0) + 3 drafts (15-2) = 2 + 39 = 41.
        await _seed(db_session)
        await _seed_actions(
            db_session,
            {ActionEventType.extract: 2, ActionEventType.draft: 3},
        )
        data = (await api_client.get("/analytics")).json()
        assert data["time_saved"]["minutes_saved"] == (2 * 1) + (3 * 13)
        assert data["time_saved"]["actions_counted"] == 5

    async def test_no_actions_yields_zero_not_volume_scaled(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Four conversations but NO recorded actions → 0 saved (the fix: figure tracks
        # work done, not conversation volume — importing newsletters no longer inflates).
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        assert data["time_saved"]["minutes_saved"] == 0
        assert data["time_saved"]["actions_counted"] == 0

    async def test_orphaned_events_are_not_counted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # An action_event whose conversation was removed survives as a ledger row
        # (ON DELETE SET NULL → conversation_id NULL), but must NOT inflate time-saved:
        # the dashboard would otherwise show minutes for work whose conversation the user
        # deleted, while Analytics (gated on conversations) reads empty. A draft normally
        # weighs 13 min; with no live conversation it counts for nothing.
        recorder = PostgresActionEventRecorder(db_session)
        await recorder.record(ActionEventType.draft, _NOW, None)
        await db_session.flush()
        data = (await api_client.get("/analytics")).json()
        assert data["time_saved"]["minutes_saved"] == 0
        assert data["time_saved"]["actions_counted"] == 0

    async def test_tracks_actions_not_conversation_volume(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Same four seeded conversations, but add drafting work: it must raise time-saved
        # well beyond the zero a same-volume no-work pipeline shows.
        await _seed(db_session)
        await _seed_actions(db_session, {ActionEventType.draft: 20})
        data = (await api_client.get("/analytics")).json()
        # 20 drafts * (15 - 2) = 260.
        assert data["time_saved"]["minutes_saved"] == 260

    async def test_baseline_map_present_on_chart_payload(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # FR-13 transparency: the active per-action baseline map is on the payload so the
        # chart can render the editable before/after, even with no actions in range.
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        baselines = {b["action_type"]: b for b in data["time_saved"]["baselines"]}
        # Full catalogue is surfaced with the documented FR-13 defaults.
        assert set(baselines) == {a.value for a in ActionEventType}
        assert baselines["draft"]["manual_minutes"] == 15
        assert baselines["draft"]["assisted_minutes"] == 2
        # App-mechanics (triaging an imported message) are credited at zero now.
        assert baselines["filter"]["manual_minutes"] == 0
        assert baselines["filter"]["assisted_minutes"] == 0

    async def test_breakdown_lists_per_action_minutes(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        await _seed_actions(
            db_session,
            {ActionEventType.research: 1, ActionEventType.import_: 4},
        )
        data = (await api_client.get("/analytics")).json()
        breakdown = {b["action_type"]: b for b in data["time_saved"]["breakdown"]}
        # research 20-2=18 * 1 = 18; import is an app-mechanic → 0 credited (count intact).
        assert breakdown["research"]["count"] == 1
        assert breakdown["research"]["minutes_saved"] == 18
        assert breakdown["import"]["count"] == 4
        assert breakdown["import"]["minutes_saved"] == 0


# ---------------------------------------------------------------------------
# Volume over time
# ---------------------------------------------------------------------------


class TestVolumeOverTime:
    async def test_volume_buckets_sum_to_total(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # created_at is DB-stamped 'now' so exact dates aren't controllable; assert
        # the per-day buckets sum to the total instead.
        await _seed(db_session)
        data = (await api_client.get("/analytics")).json()
        summed = sum(point["count"] for point in data["volume_over_time"])
        assert summed == data["total_conversations"]


# ---------------------------------------------------------------------------
# Date range filtering
# ---------------------------------------------------------------------------


class TestDateRange:
    async def test_future_date_from_yields_empty_metrics(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        # A window entirely in the future scopes out every seeded row.
        response = await api_client.get("/analytics?date_from=2099-01-01")
        assert response.status_code == 200
        data = response.json()
        assert data["total_conversations"] == 0
        assert data["volume_over_time"] == []
        assert data["channel_mix"] == []
        # Funnel still lists all seven stages, each zeroed.
        assert _funnel_counts(data["funnel"]) == {stage: 0 for stage in _ALL_STAGES}
        # Status distribution still lists all three statuses, each zeroed.
        assert _status_counts(data["status_distribution"]) == {
            status: 0 for status in _ALL_STATUSES
        }
        assert data["time_saved"]["minutes_saved"] == 0

    async def test_wide_range_includes_all(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        response = await api_client.get(
            "/analytics?date_from=2000-01-01&date_to=2099-12-31"
        )
        assert response.status_code == 200
        assert response.json()["total_conversations"] == 4


# ---------------------------------------------------------------------------
# Event-date bucketing (item 5 / FR-09) — backdated rows land in their real period
# ---------------------------------------------------------------------------

# "Last month" relative to the seed's _NOW (2026-05-01) and a "today"-ish recent day.
_LAST_MONTH = datetime(2026, 4, 10, 9, 0, tzinfo=UTC)
_TODAY = datetime(2026, 5, 20, 9, 0, tzinfo=UTC)


class TestEventDateBucketing:
    async def test_backdated_conversation_counts_in_its_event_month(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # A conversation whose message is dated LAST MONTH (created_at is DB-stamped
        # "now") must bucket on the EVENT date, not created_at. Scoping to last month
        # includes it; scoping to a window after it (a "today"-only window) excludes it.
        create, _, _ = _make_use_cases(db_session)
        await _create(
            create,
            company="BackCo",
            channel=Channel.email,
            email="backco@talent.example",
            sent_at=_LAST_MONTH,
        )
        await db_session.flush()

        in_month = (
            await api_client.get("/analytics?date_from=2026-04-01&date_to=2026-04-30")
        ).json()
        assert in_month["total_conversations"] == 1  # bucketed by event date

        today_only = (
            await api_client.get("/analytics?date_from=2026-05-15&date_to=2026-05-31")
        ).json()
        # Excluded from "today" despite being inserted now (created_at is not the key).
        assert today_only["total_conversations"] == 0

    async def test_backdated_volume_point_lands_in_event_month(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        create, _, _ = _make_use_cases(db_session)
        await _create(
            create,
            company="BackCo",
            channel=Channel.email,
            email="backco2@talent.example",
            sent_at=_LAST_MONTH,
        )
        await db_session.flush()
        data = (
            await api_client.get("/analytics?date_from=2026-04-01&date_to=2026-04-30")
        ).json()
        days = {point["date"] for point in data["volume_over_time"]}
        assert "2026-04-10" in days  # the event date, not the insert date

    async def test_backdated_action_event_buckets_by_occurred_at(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # An action_event dated last month is counted in last month's time-saved and
        # EXCLUDED from a today-only window (bucketing keys off occurred_at, item 5).
        await _seed_actions(
            db_session, {ActionEventType.draft: 2}, occurred_at=_LAST_MONTH
        )
        await _seed_actions(
            db_session, {ActionEventType.draft: 1}, occurred_at=_TODAY
        )

        last_month = (
            await api_client.get("/analytics?date_from=2026-04-01&date_to=2026-04-30")
        ).json()
        # 2 drafts last month * (15 - 2) = 26.
        assert last_month["time_saved"]["minutes_saved"] == 26
        assert last_month["time_saved"]["actions_counted"] == 2

        today_only = (
            await api_client.get("/analytics?date_from=2026-05-19&date_to=2026-05-21")
        ).json()
        # Only the single draft dated "today" counts here; last month's are excluded.
        assert today_only["time_saved"]["actions_counted"] == 1
        assert today_only["time_saved"]["minutes_saved"] == 13


class TestResponseRate:
    async def test_counts_recruiters_who_replied_after_your_message(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # ``_create`` seeds each conversation with its first INBOUND message at _NOW.
        create, _, _ = _make_use_cases(db_session)
        messages = PostgresMessageRepository(db_session)

        def _msg(conv: uuid.UUID, direction: Direction, hour: int) -> Message:
            return Message(
                direction=direction,
                channel=Channel.email,
                body="msg",
                source=MessageSource.manual,
                sent_at=_NOW.replace(hour=hour),
                conversation_id=conv,
            )

        # Conv A: you replied (10:00) AND the recruiter replied back (11:00) → responded.
        conv_a = await _create(create, company="Acme", channel=Channel.email, email="a@x.com")
        await messages.add(_msg(conv_a, Direction.outbound, 10))
        await messages.add(_msg(conv_a, Direction.inbound, 11))
        # Conv B: you replied (10:00) but no later inbound → replied, NOT responded.
        conv_b = await _create(create, company="Globex", channel=Channel.email, email="b@x.com")
        await messages.add(_msg(conv_b, Direction.outbound, 10))

        rr = (await api_client.get("/analytics")).json()["response_rate"]
        assert rr["replied"] == 2
        assert rr["responded"] == 1
        assert rr["percent"] == 50
