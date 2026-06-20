"""Integration tests for the manual add-flag endpoint (RW-1).

Powers the "manually add a flag" UI affordance: the user records an advisory
highlight (a goal-fit verdict, a profile gap, a low-confidence note) by hand. The
flag is appended via ``FlagRepository.add`` — a single insert that leaves any
pipeline-computed flags intact — and then shows up in the conversation's flag list.

Uses the ``api_client`` + ``db_session`` fixtures: each test runs inside a
rolled-back transaction so writes never bleed between tests.

Production route under test — does NOT exist yet (RED phase):
    ``POST /conversations/{conversation_id}/flags``

Scenarios:
- POST a goal_fit flag → 200 and the response echoes the supplied fields.
- GET /conversations/{id}/flags then includes the added flag.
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

_FLAG = {
    "type": "goal_fit",
    "target": "Senior role",
    "message": "Below target",
    "severity": "warn",
    "verdict": "below_target",
}


async def _seed_conversation(session: AsyncSession) -> str:
    uc = CreateConversation(
        contacts=PostgresContactRepository(session),
        conversations=PostgresConversationRepository(session),
        messages=PostgresMessageRepository(session),
        stage_events=PostgresStageEventRepository(session),
    )
    conv = await uc.execute(
        contact=Contact(name="Test Recruiter", email=None),
        channel=Channel.email,
        body="Hi Mikhail, we have a role for you.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Mid Engineer",
    )
    return str(conv.id)


class TestAddFlag:
    async def test_post_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/flags", json=_FLAG
        )
        assert resp.status_code == 200

    async def test_response_echoes_fields(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.post(f"/conversations/{conv_id}/flags", json=_FLAG)
        ).json()
        assert data["conversation_id"] == conv_id
        assert data["type"] == "goal_fit"
        assert data["target"] == "Senior role"
        assert data["message"] == "Below target"
        assert data["severity"] == "warn"
        assert data["verdict"] == "below_target"
        assert data["id"] is not None

    async def test_get_flags_includes_added_flag(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.post(f"/conversations/{conv_id}/flags", json=_FLAG)
        flags = (await api_client.get(f"/conversations/{conv_id}/flags")).json()
        assert any(
            f["target"] == "Senior role" and f["verdict"] == "below_target"
            for f in flags
        )

    async def test_severity_defaults_to_info_when_omitted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.post(
                f"/conversations/{conv_id}/flags",
                json={
                    "type": "profile_gap",
                    "target": "Kubernetes",
                    "message": "No K8s on the CV.",
                },
            )
        ).json()
        assert data["severity"] == "info"
        assert data["verdict"] is None
