"""Integration tests for the FR-12 ``GET /conversations`` list endpoint.

Uses the ``api_client`` + ``db_session`` fixtures: each test runs inside a
rolled-back transaction, so the rows seeded here never bleed into other tests.

The fixture seeds four conversations that differ across stage, channel,
needs_response and hiring_company (created via the real ``CreateConversation``
use-case backed by Postgres repos), then enriches one with an ``extractions``
row (carrying a ``summary`` + its own hiring_company/role_title) and one with a
``goal_fit`` ``flags`` row (carrying a ``verdict``). The endpoint is exercised for
the default sort, every single-field filter, pagination, and the joined
``summary`` / ``goal_fit`` projections.
"""

from datetime import UTC, datetime, timedelta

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
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact
from shared.db.enums import (
    Channel,
    ConversationStage,
    Direction,
    FlagSeverity,
    FlagType,
    FlagVerdict,
    MessageSource,
)
from shared.db.models.ai_artifacts import Extraction as ExtractionRow
from shared.db.models.ai_artifacts import Flag as FlagRow

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


class SeededPipeline:
    """The ids + key fields of the four seeded conversations, for assertions."""

    def __init__(self) -> None:
        self.acme_id: str = ""  # new / email / needs_response=True
        self.globex_id: str = ""  # interview / email / needs_response=True (+extraction)
        self.initech_id: str = ""  # new / linkedin / needs_response=False (+goal_fit)
        self.umbrella_id: str = ""  # replied / email / needs_response=False


async def _create(
    uc: CreateConversation,
    *,
    company: str,
    role: str,
    channel: Channel,
    email: str | None,
    sent_at: datetime,
) -> str:
    conv = await uc.execute(
        contact=Contact(name=f"{company} Recruiter", email=email),
        channel=channel,
        body=f"Hi Mikhail, {company} has a {role} role for you.",
        sent_at=sent_at,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company=company,
        role_title=role,
    )
    assert conv.id is not None
    return str(conv.id)


async def _seed(session: AsyncSession) -> SeededPipeline:
    contacts = PostgresContactRepository(session)
    conversations = PostgresConversationRepository(session)
    messages = PostgresMessageRepository(session)
    stage_events = PostgresStageEventRepository(session)
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    seeded = SeededPipeline()

    # All inbound first messages → needs_response=True initially. We override two
    # of them to False so the default sort (needs_response DESC) is observable.
    seeded.acme_id = await _create(
        uc,
        company="Acme",
        role="Backend Engineer",
        channel=Channel.email,
        email="acme@talent.example",
        sent_at=_NOW,
    )
    seeded.globex_id = await _create(
        uc,
        company="Globex Corp",
        role="Staff Engineer",
        channel=Channel.email,
        email="globex@talent.example",
        sent_at=_NOW + timedelta(minutes=10),
    )
    seeded.initech_id = await _create(
        uc,
        company="Initech",
        role="Platform Engineer",
        channel=Channel.linkedin,
        email="initech@talent.example",
        sent_at=_NOW + timedelta(minutes=20),
    )
    seeded.umbrella_id = await _create(
        uc,
        company="Umbrella",
        role="SRE",
        channel=Channel.email,
        email="umbrella@talent.example",
        sent_at=_NOW + timedelta(minutes=30),
    )

    # Differentiate stages and needs_response via the API so we exercise the same
    # write path the dashboard uses (PATCH writes stage + status).
    from dataclasses import replace

    # globex → interview, keep needs_response=True
    globex = await conversations.get(__import__("uuid").UUID(seeded.globex_id))
    assert globex is not None
    await conversations.update(replace(globex, stage=ConversationStage.interview))

    # initech → needs_response=False (linkedin row)
    initech = await conversations.get(__import__("uuid").UUID(seeded.initech_id))
    assert initech is not None
    await conversations.update(replace(initech, needs_response=False))

    # umbrella → replied stage, needs_response=False
    umbrella = await conversations.get(__import__("uuid").UUID(seeded.umbrella_id))
    assert umbrella is not None
    await conversations.update(
        replace(umbrella, stage=ConversationStage.replied, needs_response=False)
    )

    # Enrich globex with an extraction carrying a summary.
    session.add(
        ExtractionRow(
            conversation_id=__import__("uuid").UUID(seeded.globex_id),
            summary="Staff role, strong fit, remote-friendly.",
            confidence={},
        )
    )
    # A goal_fit flag on initech (carries a verdict).
    session.add(
        FlagRow(
            conversation_id=__import__("uuid").UUID(seeded.initech_id),
            type=FlagType.goal_fit,
            verdict=FlagVerdict.on_target,
            target="Platform Engineer",
            message="Matches your target roles.",
            severity=FlagSeverity.info,
        )
    )
    await session.flush()
    return seeded


def _ids(items: list[dict]) -> list[str]:
    return [item["id"] for item in items]


# ---------------------------------------------------------------------------
# Default listing + sort
# ---------------------------------------------------------------------------


class TestListDefault:
    async def test_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        response = await api_client.get("/conversations")
        assert response.status_code == 200

    async def test_returns_all_four(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        data = (await api_client.get("/conversations")).json()
        assert data["total"] == 4
        assert len(data["items"]) == 4
        assert set(_ids(data["items"])) == {
            seeded.acme_id,
            seeded.globex_id,
            seeded.initech_id,
            seeded.umbrella_id,
        }

    async def test_echoes_page_and_page_size(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/conversations")).json()
        assert data["page"] == 1
        assert data["page_size"] == 20

    async def test_needs_response_rows_sorted_first(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        # acme + globex are needs_response=True; they must precede the two False rows.
        first_two = set(_ids(items[:2]))
        assert first_two == {seeded.acme_id, seeded.globex_id}
        assert all(item["needs_response"] for item in items[:2])
        assert not any(item["needs_response"] for item in items[2:])

    async def test_within_needs_response_group_sorted_by_event_date_desc(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Default order within a needs_response group is by the latest message's
        # sent_at DESC (the real event date, FR-09) — NOT insertion/updated_at order.
        # The seed gives each conversation one message at a distinct sent_at:
        #   acme=_NOW, globex=_NOW+10m (needs_response group); initech=_NOW+20m,
        #   umbrella=_NOW+30m (the other group). So each group is newest-first.
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        # Group 1 (needs_response=True): globex (newer) before acme (older).
        assert _ids(items[:2]) == [seeded.globex_id, seeded.acme_id]
        # Group 2 (needs_response=False): umbrella (newer) before initech (older).
        assert _ids(items[2:]) == [seeded.umbrella_id, seeded.initech_id]

    async def test_list_item_exposes_event_date(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # FR-09 item 5: each row carries ``last_message_at`` = the latest message's
        # sent_at (the real event date), so the UI shows the true date — not ingest
        # time / updated_at. globex's message is newer (NOW+10m) than acme's (NOW).
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        by_id = {item["id"]: item for item in items}
        assert all(item["last_message_at"] is not None for item in items)
        assert (
            by_id[str(seeded.globex_id)]["last_message_at"]
            > by_id[str(seeded.acme_id)]["last_message_at"]
        )


# ---------------------------------------------------------------------------
# Single-field filters (AND semantics)
# ---------------------------------------------------------------------------


class TestFilters:
    async def test_filter_stage_new(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        data = (await api_client.get("/conversations?stage=new")).json()
        # Only acme stayed in 'new' (globex→interview, umbrella→replied, initech=new).
        assert set(_ids(data["items"])) == {seeded.acme_id, seeded.initech_id}
        assert all(item["stage"] == "new" for item in data["items"])

    async def test_filter_needs_response_true(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        data = (await api_client.get("/conversations?needs_response=true")).json()
        assert set(_ids(data["items"])) == {seeded.acme_id, seeded.globex_id}
        assert data["total"] == 2
        assert all(item["needs_response"] for item in data["items"])

    async def test_filter_company_case_insensitive_substring(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        # 'globe' is a lowercase substring of 'Globex Corp'.
        data = (await api_client.get("/conversations?company=globe")).json()
        assert _ids(data["items"]) == [seeded.globex_id]

    async def test_filter_channel_email(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        data = (await api_client.get("/conversations?channel=email")).json()
        # acme, globex, umbrella are email; initech is linkedin.
        assert set(_ids(data["items"])) == {
            seeded.acme_id,
            seeded.globex_id,
            seeded.umbrella_id,
        }
        assert all(item["channel"] == "email" for item in data["items"])

    async def test_filter_goal_fit_on_target(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        data = (await api_client.get("/conversations?goal_fit=on_target")).json()
        assert _ids(data["items"]) == [seeded.initech_id]

    async def test_filter_no_match_returns_empty(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        data = (await api_client.get("/conversations?company=nonexistent")).json()
        assert data["items"] == []
        assert data["total"] == 0


# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------


class TestPagination:
    async def test_pages_are_disjoint_and_total_is_full_count(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        page1 = (await api_client.get("/conversations?page_size=2&page=1")).json()
        page2 = (await api_client.get("/conversations?page_size=2&page=2")).json()

        assert page1["total"] == 4
        assert page2["total"] == 4
        assert len(page1["items"]) == 2
        assert len(page2["items"]) == 2

        ids1 = set(_ids(page1["items"]))
        ids2 = set(_ids(page2["items"]))
        assert ids1.isdisjoint(ids2)
        assert len(ids1 | ids2) == 4

    async def test_page_size_echoed(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _seed(db_session)
        page2 = (await api_client.get("/conversations?page_size=2&page=2")).json()
        assert page2["page"] == 2
        assert page2["page_size"] == 2


# ---------------------------------------------------------------------------
# Joined projections: summary (extraction) + goal_fit (flag)
# ---------------------------------------------------------------------------


class TestJoinedProjections:
    async def test_item_with_extraction_shows_summary(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        globex = next(i for i in items if i["id"] == seeded.globex_id)
        assert globex["summary"] == "Staff role, strong fit, remote-friendly."

    async def test_item_without_extraction_has_null_summary(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        acme = next(i for i in items if i["id"] == seeded.acme_id)
        assert acme["summary"] is None

    async def test_item_with_goal_fit_flag_shows_verdict(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        initech = next(i for i in items if i["id"] == seeded.initech_id)
        assert initech["goal_fit"] == "on_target"

    async def test_item_without_goal_fit_flag_has_null(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        items = (await api_client.get("/conversations")).json()["items"]
        acme = next(i for i in items if i["id"] == seeded.acme_id)
        assert acme["goal_fit"] is None


# ---------------------------------------------------------------------------
# Route ordering: /conversations must not shadow /conversations/{id}
# ---------------------------------------------------------------------------


class TestRouteOrdering:
    async def test_detail_route_still_works(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        seeded = await _seed(db_session)
        response = await api_client.get(f"/conversations/{seeded.globex_id}")
        assert response.status_code == 200
        assert response.json()["conversation"]["id"] == seeded.globex_id


# ---------------------------------------------------------------------------
# Event-date (FR-09) list ordering: the latest message's sent_at wins over
# created_at / updated_at / insertion order.
# ---------------------------------------------------------------------------


class TestEventDateOrdering:
    async def test_list_orders_by_latest_message_sent_at_not_insertion(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """A conversation whose newest message is OLDER sorts BELOW one with a newer
        newest-message — regardless of created_at/updated_at/insertion order (FR-09).

        ``old_event`` is created LAST (so its created_at/updated_at are the newest) yet
        its only message is a month old; ``new_event`` is created FIRST yet its newest
        message is recent. Event-date ordering must put ``new_event`` first.
        """
        contacts = PostgresContactRepository(db_session)
        conversations = PostgresConversationRepository(db_session)
        messages = PostgresMessageRepository(db_session)
        stage_events = PostgresStageEventRepository(db_session)
        create = CreateConversation(
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
        )

        old = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
        recent = datetime(2026, 4, 30, 9, 0, tzinfo=UTC)

        # Created FIRST but carries the RECENT event date.
        new_event = await create.execute(
            contact=Contact(name="NewEvt Recruiter", email="newevt@evt.example"),
            channel=Channel.email,
            body="Recent message.",
            sent_at=recent,
            source=MessageSource.paste,
            direction=Direction.inbound,
            hiring_company="EvtOrderCo NewEvt",
            role_title="Engineer",
        )
        # Created LAST (newest created_at/updated_at) but carries the OLD event date.
        old_event = await create.execute(
            contact=Contact(name="OldEvt Recruiter", email="oldevt@evt.example"),
            channel=Channel.email,
            body="A month-old message.",
            sent_at=old,
            source=MessageSource.paste,
            direction=Direction.inbound,
            hiring_company="EvtOrderCo OldEvt",
            role_title="Engineer",
        )
        assert new_event.id is not None and old_event.id is not None
        await db_session.flush()

        # Both share the 'EvtOrderCo' company prefix and the same needs_response, so the
        # only thing separating them in the list is the event-date tiebreaker.
        data = (await api_client.get("/conversations?company=EvtOrderCo")).json()
        ids = _ids(data["items"])
        assert ids == [str(new_event.id), str(old_event.id)], (
            "newer newest-message must sort first despite older created_at/updated_at"
        )

    async def test_appended_recent_message_lifts_an_older_conversation(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """Appending a NEWER message to the older-created conversation lifts it above a
        conversation created later — proving the sort key is MAX(message.sent_at), not
        created_at."""
        contacts = PostgresContactRepository(db_session)
        conversations = PostgresConversationRepository(db_session)
        messages = PostgresMessageRepository(db_session)
        stage_events = PostgresStageEventRepository(db_session)
        create = CreateConversation(
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
        )
        append = AppendMessage(conversations=conversations, messages=messages)

        base = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)

        # 'first' is created first with an old message...
        first = await create.execute(
            contact=Contact(name="First Recruiter", email="first@lift.example"),
            channel=Channel.email,
            body="Old opener.",
            sent_at=base,
            source=MessageSource.paste,
            direction=Direction.inbound,
            hiring_company="LiftCo First",
            role_title="Engineer",
        )
        # 'second' is created later with a message a week after 'first's opener.
        second = await create.execute(
            contact=Contact(name="Second Recruiter", email="second@lift.example"),
            channel=Channel.email,
            body="Newer opener.",
            sent_at=base + timedelta(days=7),
            source=MessageSource.paste,
            direction=Direction.inbound,
            hiring_company="LiftCo Second",
            role_title="Engineer",
        )
        assert first.id is not None and second.id is not None

        # Now a brand-new inbound lands on 'first' dated AFTER 'second's newest — its
        # MAX(sent_at) overtakes 'second', so it must sort first by event date.
        await append.execute(
            conversation_id=first.id,
            body="A much later reply on the first thread.",
            direction=Direction.inbound,
            channel=Channel.email,
            source=MessageSource.email,
            sent_at=base + timedelta(days=14),
        )
        await db_session.flush()

        data = (await api_client.get("/conversations?company=LiftCo")).json()
        assert _ids(data["items"]) == [str(first.id), str(second.id)]
