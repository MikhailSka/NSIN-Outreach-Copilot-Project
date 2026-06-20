"""Integration tests for the FR-06 editable research brief API (SET-1).

Uses the ``api_client`` + ``db_session`` fixtures; every test runs inside a
rolled-back transaction. Seeds a conversation + brief via the real repositories
on the test session, then exercises ``PATCH /conversations/{id}/brief``.

Scenarios:
- PATCH a field → 200 and the change is reflected by ``GET .../brief``.
- PATCH untouched fields stay as seeded (partial update).
- PATCH when no brief exists → 404.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from features.research.adapters.outbound.postgres.research_brief_repository import (
    PostgresResearchBriefRepository,
)
from features.research.domain.models import Brief, Source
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

_NOW = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)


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
        body="Hi Mikhail, we have a role at Globex Corp.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Staff Engineer",
    )
    return str(conv.id)


async def _seed_brief(session: AsyncSession, conversation_id: str) -> Brief:
    repo = PostgresResearchBriefRepository(session)
    brief = Brief(
        conversation_id=UUID(conversation_id),
        researched_company="Globex Corp",
        company_summary="Original summary.",
        company_size="1000-5000",
        news=["Original news."],
        sources=[Source(title="About", url="https://globex.com/about")],
        position_requirements=["Python"],
        position_responsibilities=["Design APIs"],
        relevance_notes="Original notes.",
        fit_flags=[],
    )
    return await repo.upsert(brief)


class TestPatchBriefReflected:
    async def test_patch_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        response = await api_client.patch(
            f"/conversations/{conv_id}/brief",
            json={"company_summary": "new"},
        )
        assert response.status_code == 200

    async def test_patch_response_reflects_change(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (
            await api_client.patch(
                f"/conversations/{conv_id}/brief",
                json={"company_summary": "new"},
            )
        ).json()
        assert data["company_summary"] == "new"

    async def test_get_after_patch_reflects_change(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/brief",
            json={"company_summary": "new summary via GET"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert data["company_summary"] == "new summary via GET"

    async def test_patch_updates_list_field(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (
            await api_client.patch(
                f"/conversations/{conv_id}/brief",
                json={"position_requirements": ["Go", "Rust"]},
            )
        ).json()
        assert data["position_requirements"] == ["Go", "Rust"]

    async def test_patch_preserves_untouched_fields(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/brief",
            json={"company_summary": "changed"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        # company_size was not patched → stays as seeded.
        assert data["company_size"] == "1000-5000"
        # sources are not editable here → preserved.
        assert data["sources"][0]["url"] == "https://globex.com/about"


class TestPatchBriefNotFound:
    async def test_patch_no_brief_returns_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # No brief seeded.
        response = await api_client.patch(
            f"/conversations/{conv_id}/brief",
            json={"company_summary": "x"},
        )
        assert response.status_code == 404

    async def test_patch_unknown_conversation_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.patch(
            f"/conversations/{uuid4()}/brief",
            json={"company_summary": "x"},
        )
        assert response.status_code == 404
