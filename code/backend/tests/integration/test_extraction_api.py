"""Integration tests for the FR-05 extraction API.

Uses the ``api_client`` + ``db_session`` fixtures from conftest; each test
runs inside a rolled-back transaction.

Scenarios:
- GET /conversations/{id}/extraction → 200 with the persisted fields.
- PATCH /conversations/{id}/extraction updates compensation and sets
  edited_by_user=True; subsequent GET reflects the change.
- GET /conversations/{id}/extraction for a conversation with no extraction → 404.
- Postgres extraction repo: upsert + get_by_conversation round-trip,
  including JSONB fields (tech_stack, confidence).
"""

from datetime import UTC, datetime
from uuid import uuid4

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

# Production modules — do not exist yet (RED).
from features.extraction.adapters.outbound.postgres.extraction_repository import (
    PostgresExtractionRepository,
)
from features.extraction.domain.models import Extraction
from shared.db.enums import Channel, Direction, MessageSource, Seniority, RemoteMode

pytestmark = pytest.mark.asyncio(loop_scope="session")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via the real use-case backed by Postgres repos.
    Returns the conversation UUID as a string."""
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
        body="Hi Mikhail, we have a senior Python role for you.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Acme Corp",
        role_title="Senior Python Developer",
    )
    return str(conv.id)


async def _seed_extraction(session: AsyncSession, conversation_id: str) -> Extraction:
    """Persist a minimal extraction row via the Postgres repo."""
    from uuid import UUID

    repo = PostgresExtractionRepository(session)
    extraction = Extraction(
        conversation_id=UUID(conversation_id),
        source_message_id=None,
        role_title="Senior Python Developer",
        hiring_company="Acme Corp",
        seniority=Seniority.senior,
        remote=RemoteMode.hybrid,
        compensation="25 000 PLN/month",
        tech_stack=["Python", "FastAPI"],
        key_points=["Remote-friendly", "Equity"],
        summary="Senior Python role at Acme Corp, Warsaw/hybrid.",
        confidence={"role_title": 0.95, "compensation": 0.7},
        edited_by_user=False,
    )
    return await repo.upsert(extraction)


# ---------------------------------------------------------------------------
# GET /conversations/{id}/extraction
# ---------------------------------------------------------------------------


class TestGetExtraction:
    async def test_get_existing_extraction_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        response = await api_client.get(f"/conversations/{conv_id}/extraction")
        assert response.status_code == 200

    async def test_get_returns_role_title(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["role_title"] == "Senior Python Developer"

    async def test_get_returns_hiring_company(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["hiring_company"] == "Acme Corp"

    async def test_get_returns_summary(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["summary"] == "Senior Python role at Acme Corp, Warsaw/hybrid."

    async def test_get_returns_tech_stack_jsonb(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["tech_stack"] == ["Python", "FastAPI"]

    async def test_get_returns_confidence_jsonb(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["confidence"] == {"role_title": 0.95, "compensation": 0.7}

    async def test_get_returns_edited_by_user_false(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["edited_by_user"] is False

    async def test_get_no_extraction_returns_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # No extraction seeded for this conversation.
        response = await api_client.get(f"/conversations/{conv_id}/extraction")
        assert response.status_code == 404

    async def test_get_unknown_conversation_id_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.get(f"/conversations/{uuid4()}/extraction")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /conversations/{id}/extraction
# ---------------------------------------------------------------------------


class TestPatchExtraction:
    async def test_patch_compensation_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        response = await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"compensation": "30 000 PLN/month"},
        )
        assert response.status_code == 200

    async def test_patch_compensation_reflected_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"compensation": "30 000 PLN/month"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["compensation"] == "30 000 PLN/month"

    async def test_patch_sets_edited_by_user_true(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"role_title": "Staff Python Developer"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["edited_by_user"] is True

    async def test_patch_role_title_reflected_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"role_title": "Staff Python Developer"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        assert data["role_title"] == "Staff Python Developer"

    async def test_patch_preserves_unmodified_fields(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"compensation": "32k"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}/extraction")).json()
        # hiring_company should be untouched.
        assert data["hiring_company"] == "Acme Corp"

    async def test_patch_no_extraction_returns_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # No extraction seeded — PATCH should 404.
        response = await api_client.patch(
            f"/conversations/{conv_id}/extraction",
            json={"compensation": "32k"},
        )
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Postgres repository unit — upsert + get_by_conversation round-trip
# ---------------------------------------------------------------------------


class TestPostgresExtractionRepository:
    async def test_upsert_creates_new_record(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        extraction = Extraction(
            conversation_id=UUID(conv_id_str),
            source_message_id=None,
            summary="Test summary.",
        )
        result = await repo.upsert(extraction)
        assert result.id is not None

    async def test_get_by_conversation_returns_none_when_absent(
        self, db_session: AsyncSession
    ) -> None:
        repo = PostgresExtractionRepository(db_session)
        result = await repo.get_by_conversation(uuid4())
        assert result is None

    async def test_upsert_then_get_round_trips_role_title(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        extraction = Extraction(
            conversation_id=UUID(conv_id_str),
            source_message_id=None,
            role_title="Round-trip title",
            summary="Summary.",
        )
        await repo.upsert(extraction)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.role_title == "Round-trip title"

    async def test_upsert_then_get_round_trips_tech_stack_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        extraction = Extraction(
            conversation_id=UUID(conv_id_str),
            source_message_id=None,
            tech_stack=["Rust", "WASM", "PostgreSQL"],
            summary="Summary.",
        )
        await repo.upsert(extraction)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.tech_stack == ["Rust", "WASM", "PostgreSQL"]

    async def test_upsert_then_get_round_trips_confidence_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        confidence = {"role_title": 0.88, "seniority": 0.6}
        extraction = Extraction(
            conversation_id=UUID(conv_id_str),
            source_message_id=None,
            confidence=confidence,
            summary="Summary.",
        )
        await repo.upsert(extraction)
        stored = await repo.get_by_conversation(UUID(conv_id_str))
        assert stored is not None
        assert stored.confidence == confidence

    async def test_second_upsert_overwrites_first(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        conv_id = UUID(conv_id_str)

        first = Extraction(
            conversation_id=conv_id,
            source_message_id=None,
            role_title="First title",
            summary="First.",
        )
        first_stored = await repo.upsert(first)

        second = Extraction(
            conversation_id=conv_id,
            source_message_id=None,
            id=first_stored.id,
            role_title="Second title",
            summary="Second.",
        )
        await repo.upsert(second)

        stored = await repo.get_by_conversation(conv_id)
        assert stored is not None
        assert stored.role_title == "Second title"

    async def test_upsert_returns_domain_object_with_id(
        self, db_session: AsyncSession
    ) -> None:
        from uuid import UUID

        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresExtractionRepository(db_session)
        extraction = Extraction(
            conversation_id=UUID(conv_id_str),
            source_message_id=None,
            summary="Summary.",
        )
        result = await repo.upsert(extraction)
        assert isinstance(result, Extraction)
        assert result.id is not None
        assert result.created_at is not None
