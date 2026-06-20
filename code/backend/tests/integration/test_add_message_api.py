"""Integration tests for the manual add-message endpoint (RW-1).

Powers the "manually add a message to a thread" UI affordance: the user records
a reply they sent off-app, or a reply they received outside auto-capture. The
message is appended verbatim and ``needs_response`` is recomputed from the full
thread (an outbound reply clears it; a later inbound re-raises it).

Uses the ``api_client`` + ``db_session`` fixtures from this module's conftest:
each test runs inside a rolled-back transaction so writes never bleed between
tests.

Production route under test — does NOT exist yet (RED phase):
    ``POST /conversations/{conversation_id}/messages``

Scenarios:
- Append an OUTBOUND message → 200; GET shows it verbatim and needs_response=false.
- A follow-up INBOUND message → needs_response=true.
- Empty body → 422.
- Unknown conversation → 404.
"""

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
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact
from shared.db.enums import Channel, Direction, MessageSource

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation (one inbound message) via the real Postgres repos.
    Returns the conversation UUID as a string."""
    uc = CreateConversation(
        contacts=PostgresContactRepository(session),
        conversations=PostgresConversationRepository(session),
        messages=PostgresMessageRepository(session),
        stage_events=PostgresStageEventRepository(session),
    )
    conv = await uc.execute(
        contact=Contact(name="Test Recruiter", email=None),
        channel=Channel.email,
        body="Hi Mikhail, we have a Senior role for you.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Senior Engineer",
    )
    return str(conv.id)


class TestAddMessageOutbound:
    async def test_post_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": "I replied off-app"},
        )
        assert resp.status_code == 200

    async def test_response_is_the_appended_message(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": "I replied off-app"},
        )
        data = resp.json()
        assert data["direction"] == "outbound"
        assert data["body"] == "I replied off-app"
        # User-added → source is manual; channel defaults to the conversation's.
        assert data["source"] == "manual"
        assert data["channel"] == "email"

    async def test_get_shows_appended_outbound_verbatim(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": "I replied off-app"},
        )
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        bodies = [(m["direction"], m["body"]) for m in detail["messages"]]
        assert ("outbound", "I replied off-app") in bodies

    async def test_outbound_clears_needs_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": "I replied off-app"},
        )
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["needs_response"] is False


class TestAddMessageInboundFollowUp:
    async def test_follow_up_inbound_raises_needs_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # First the user replies (clears needs_response)...
        await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": "I replied off-app"},
        )
        # ...then a new inbound message arrives (re-raises it).
        resp = await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "inbound", "body": "they replied"},
        )
        assert resp.status_code == 200
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["needs_response"] is True


class TestAddMessageRecordsAction:
    """End-to-end: a manual add-message records a ``message_added`` action_event row
    (FR-13 / ADR-016), visible through the analytics endpoint — proving the full HTTP →
    composition → Postgres recorder → analytics-query path, not just the unit fakes."""

    async def test_manual_add_message_shows_in_analytics_breakdown(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # Two manual messages with explicit (event-date) sent_at.
        for body in ("first reply", "second reply"):
            resp = await api_client.post(
                f"/conversations/{conv_id}/messages",
                json={
                    "direction": "outbound",
                    "body": body,
                    "sent_at": "2026-05-01T10:00:00Z",
                },
            )
            assert resp.status_code == 200

        data = (await api_client.get("/analytics")).json()
        breakdown = {b["action_type"]: b for b in data["time_saved"]["breakdown"]}
        assert breakdown.get("message_added", {}).get("count") == 2
        # message_added is a manual app-mechanic — recorded (count intact) but credited at 0.
        assert breakdown["message_added"]["minutes_saved"] == 0


class TestAddMessageValidation:
    async def test_empty_body_is_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/messages",
            json={"direction": "outbound", "body": ""},
        )
        assert resp.status_code == 422

    async def test_unknown_conversation_is_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        resp = await api_client.post(
            "/conversations/00000000-0000-0000-0000-000000000000/messages",
            json={"direction": "inbound", "body": "hello?"},
        )
        assert resp.status_code == 404
