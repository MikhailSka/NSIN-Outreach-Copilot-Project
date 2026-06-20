"""Integration tests for the FR-06 research brief API and Postgres repository.

Uses the ``api_client`` + ``db_session`` fixtures from conftest; every test
runs inside a rolled-back transaction.

Scenarios:
- GET /conversations/{id}/brief → 200 with sources/news/requirements when a
  brief exists.
- GET /conversations/{id}/brief → 404 when no brief exists for the conversation.
- Postgres repo upsert + get_by_conversation round-trip (JSONB fields: news,
  sources, requirements, responsibilities, fit_flags).
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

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

# Production modules — do NOT exist yet (RED phase).
from features.research.adapters.outbound.postgres.research_brief_repository import (
    PostgresResearchBriefRepository,
)
from features.research.domain.models import Brief, Source

pytestmark = pytest.mark.asyncio(loop_scope="session")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via the real use-case. Returns UUID as string."""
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
    """Persist a research brief via the Postgres repo."""
    repo = PostgresResearchBriefRepository(session)
    brief = Brief(
        conversation_id=UUID(conversation_id),
        researched_company="Globex Corp",
        company_summary="Globex Corp builds energy infrastructure.",
        company_size="1000-5000",
        news=["Globex won Best Employer 2025."],
        sources=[Source(title="Globex About", url="https://globex.com/about")],
        position_source_url="https://jobs.globex.com/1",
        position_requirements=["Python", "FastAPI"],
        position_responsibilities=["Design APIs", "Review PRs"],
        relevance_notes="Strong Python match.",
        fit_flags=[],
    )
    return await repo.upsert(brief)


# ---------------------------------------------------------------------------
# GET /conversations/{id}/brief
# ---------------------------------------------------------------------------


class TestGetResearchBrief:
    async def test_get_existing_brief_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        response = await api_client.get(f"/conversations/{conv_id}/brief")
        assert response.status_code == 200

    async def test_get_returns_researched_company(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert data["researched_company"] == "Globex Corp"

    async def test_get_returns_company_summary(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert data["company_summary"] == "Globex Corp builds energy infrastructure."

    async def test_get_returns_sources_jsonb(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert len(data["sources"]) == 1
        assert data["sources"][0]["url"] == "https://globex.com/about"

    async def test_get_returns_news_jsonb(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert "Globex won Best Employer 2025." in data["news"]

    async def test_get_returns_position_requirements_jsonb(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert "Python" in data["position_requirements"]

    async def test_get_no_brief_returns_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # No brief seeded.
        response = await api_client.get(f"/conversations/{conv_id}/brief")
        assert response.status_code == 404

    async def test_get_unknown_conversation_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.get(f"/conversations/{uuid4()}/brief")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Postgres repository — upsert + get_by_conversation round-trip
# ---------------------------------------------------------------------------


class TestPostgresResearchBriefRepository:
    async def test_upsert_creates_new_record(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="TestCo",
            sources=[],
        )
        result = await repo.upsert(brief)
        assert result.id is not None

    async def test_upsert_returns_domain_brief_with_generated_at(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="TestCo",
            sources=[],
        )
        result = await repo.upsert(brief)
        assert result.generated_at is not None

    async def test_get_by_conversation_returns_none_when_absent(
        self, db_session: AsyncSession
    ) -> None:
        repo = PostgresResearchBriefRepository(db_session)
        result = await repo.get_by_conversation(uuid4())
        assert result is None

    async def test_round_trip_researched_company(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="RoundTripCo",
            sources=[],
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.researched_company == "RoundTripCo"

    async def test_round_trip_news_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="NewsCo",
            news=["Breaking: NewsCo acquired.", "NewsCo IPO 2025."],
            sources=[],
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.news == ["Breaking: NewsCo acquired.", "NewsCo IPO 2025."]

    async def test_round_trip_sources_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        sources = [
            Source(title="SourceA", url="https://a.com"),
            Source(title="SourceB", url="https://b.com"),
        ]
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="SourceCo",
            sources=sources,
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        stored_urls = {s.url for s in stored.sources}
        assert stored_urls == {"https://a.com", "https://b.com"}

    async def test_round_trip_position_requirements_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="ReqCo",
            sources=[],
            position_requirements=["Python", "Docker", "PostgreSQL"],
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.position_requirements == ["Python", "Docker", "PostgreSQL"]

    async def test_round_trip_position_responsibilities_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="RespCo",
            sources=[],
            position_responsibilities=["Lead backend team", "Own the API design"],
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.position_responsibilities == ["Lead backend team", "Own the API design"]

    async def test_round_trip_fit_flags_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        brief = Brief(
            conversation_id=UUID(conv_id_str),
            researched_company="FlagCo",
            sources=[],
            fit_flags=["limited research", "relocation required"],
        )
        await repo.upsert(brief)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert "limited research" in stored.fit_flags

    async def test_second_upsert_overwrites_first(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresResearchBriefRepository(db_session)
        conv_id = UUID(conv_id_str)

        first = Brief(
            conversation_id=conv_id,
            researched_company="FirstCo",
            sources=[],
        )
        first_stored = await repo.upsert(first)

        second = Brief(
            conversation_id=conv_id,
            researched_company="SecondCo",
            sources=[],
            id=first_stored.id,
        )
        await repo.upsert(second)

        stored = await repo.get_by_conversation(conv_id)
        assert stored is not None
        assert stored.researched_company == "SecondCo"
