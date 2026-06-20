"""Integration tests for the FR-07 draft API and Postgres repository.

Uses the ``api_client`` + ``db_session`` fixtures from conftest; every test runs
inside a rolled-back transaction.

Scenarios:
- GET /conversations/{id}/draft → 200 with body + included_points + tone when a
  current draft exists.
- GET /conversations/{id}/draft → 404 when no draft exists for the conversation.
- GET /conversations/{id}/draft → 404 for a completely unknown conversation id.
- Postgres repo: add + get_current round-trip (body, included_points JSONB, tone,
  length_target).
- Postgres repo: demote_current flips the existing current draft; subsequent add
  leaves exactly one is_current=True.
- Postgres repo: get_current returns None when no drafts exist.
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
from shared.db.enums import Channel, Direction, DraftTone, MessageSource

# Production modules — do NOT exist yet (RED phase).
from features.drafting.adapters.outbound.postgres.draft_repository import (
    PostgresDraftRepository,
)
from features.drafting.domain.models import Draft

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
        body="Hi Mikhail, we have a Staff Engineer role at Globex Corp.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Staff Engineer",
    )
    return str(conv.id)


async def _seed_draft(
    session: AsyncSession,
    conversation_id: str,
    *,
    body: str = "Thanks for reaching out. I have FastAPI experience.",
    included_points: list[str] | None = None,
    tone: DraftTone = DraftTone.warm_professional,
    length_target: int = 150,
    is_current: bool = True,
) -> Draft:
    """Persist a draft via the Postgres repo and return the persisted domain object."""
    repo = PostgresDraftRepository(session)
    draft = Draft(
        conversation_id=UUID(conversation_id),
        body=body,
        included_points=included_points or ["FastAPI production experience", "5 yrs Python"],
        tone=tone,
        length_target=length_target,
        is_current=is_current,
        edited_by_user=False,
    )
    return await repo.add(draft)


# ---------------------------------------------------------------------------
# GET /conversations/{id}/draft
# ---------------------------------------------------------------------------


class TestGetDraftEndpoint:
    async def test_get_existing_draft_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        response = await api_client.get(f"/conversations/{conv_id}/draft")
        assert response.status_code == 200

    async def test_get_returns_body(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id, body="My custom draft body.")
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["body"] == "My custom draft body."

    async def test_get_returns_included_points(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(
            db_session,
            conv_id,
            included_points=["Point A", "Point B"],
        )
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert "Point A" in data["included_points"]
        assert "Point B" in data["included_points"]

    async def test_get_returns_tone(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id, tone=DraftTone.formal)
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["tone"] == "formal"

    async def test_get_returns_warm_professional_default_tone(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id, tone=DraftTone.warm_professional)
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["tone"] == "warm_professional"

    async def test_get_returns_conversation_id(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["conversation_id"] == conv_id

    async def test_get_no_draft_returns_404(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # No draft seeded.
        response = await api_client.get(f"/conversations/{conv_id}/draft")
        assert response.status_code == 404

    async def test_get_unknown_conversation_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.get(f"/conversations/{uuid4()}/draft")
        assert response.status_code == 404

    async def test_get_returns_current_draft_not_demoted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """When two drafts exist for the same conversation, the endpoint returns
        the current (is_current=True) one, not the demoted one."""
        conv_id = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)

        # Add first draft.
        first = Draft(
            conversation_id=UUID(conv_id),
            body="First draft.",
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(first)

        # Demote, then add second.
        await repo.demote_current(UUID(conv_id))
        second = Draft(
            conversation_id=UUID(conv_id),
            body="Second draft — the current one.",
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(second)

        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["body"] == "Second draft — the current one."


# ---------------------------------------------------------------------------
# Postgres repository — add + get_current round-trip
# ---------------------------------------------------------------------------


class TestPostgresDraftRepository:
    async def test_add_creates_new_record(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Test body.",
            is_current=True,
            edited_by_user=False,
        )
        result = await repo.add(draft)
        assert result.id is not None

    async def test_add_returns_domain_draft_with_generated_at(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Test body.",
            is_current=True,
            edited_by_user=False,
        )
        result = await repo.add(draft)
        assert result.generated_at is not None

    async def test_get_current_returns_none_when_absent(
        self, db_session: AsyncSession
    ) -> None:
        repo = PostgresDraftRepository(db_session)
        result = await repo.get_current(uuid4())
        assert result is None

    async def test_round_trip_body(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Round-trip body.",
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(draft)
        stored = await repo.get_current(UUID(conv_id_str))
        assert stored is not None
        assert stored.body == "Round-trip body."

    async def test_round_trip_included_points_jsonb(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        points = ["Point A", "Point B", "Point C"]
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Body with points.",
            included_points=points,
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(draft)
        stored = await repo.get_current(UUID(conv_id_str))
        assert stored is not None
        assert stored.included_points == points

    async def test_round_trip_tone(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Formal draft.",
            tone=DraftTone.formal,
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(draft)
        stored = await repo.get_current(UUID(conv_id_str))
        assert stored is not None
        assert stored.tone == DraftTone.formal

    async def test_round_trip_length_target(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Draft with custom length.",
            length_target=300,
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(draft)
        stored = await repo.get_current(UUID(conv_id_str))
        assert stored is not None
        assert stored.length_target == 300

    async def test_round_trip_default_tone_warm_professional(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        # Rely on domain default — no explicit tone.
        draft = Draft(
            conversation_id=UUID(conv_id_str),
            body="Default tone draft.",
            is_current=True,
            edited_by_user=False,
        )
        await repo.add(draft)
        stored = await repo.get_current(UUID(conv_id_str))
        assert stored is not None
        assert stored.tone == DraftTone.warm_professional

    async def test_demote_current_flips_is_current_to_false(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        conv_id = UUID(conv_id_str)

        await repo.add(
            Draft(
                conversation_id=conv_id,
                body="First draft.",
                is_current=True,
                edited_by_user=False,
            )
        )
        # get_current should find it.
        assert await repo.get_current(conv_id) is not None

        await repo.demote_current(conv_id)

        # After demotion the current slot should be empty.
        assert await repo.get_current(conv_id) is None

    async def test_add_second_draft_after_demote_leaves_one_current(
        self, db_session: AsyncSession
    ) -> None:
        """Demote + add is the canonical lifecycle: exactly one is_current=True."""
        conv_id_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        conv_id = UUID(conv_id_str)

        await repo.add(
            Draft(
                conversation_id=conv_id,
                body="First.",
                is_current=True,
                edited_by_user=False,
            )
        )
        await repo.demote_current(conv_id)
        second = await repo.add(
            Draft(
                conversation_id=conv_id,
                body="Second.",
                is_current=True,
                edited_by_user=False,
            )
        )

        current = await repo.get_current(conv_id)
        assert current is not None
        assert current.id == second.id
        assert current.body == "Second."

    async def test_demote_current_does_not_affect_other_conversation(
        self, db_session: AsyncSession
    ) -> None:
        conv_a_str = await _seed_conversation(db_session)
        conv_b_str = await _seed_conversation(db_session)
        repo = PostgresDraftRepository(db_session)
        conv_a = UUID(conv_a_str)
        conv_b = UUID(conv_b_str)

        await repo.add(
            Draft(
                conversation_id=conv_a,
                body="Conv A draft.",
                is_current=True,
                edited_by_user=False,
            )
        )
        await repo.add(
            Draft(
                conversation_id=conv_b,
                body="Conv B draft.",
                is_current=True,
                edited_by_user=False,
            )
        )

        # Demote conv A; conv B's draft must remain current.
        await repo.demote_current(conv_a)

        b_current = await repo.get_current(conv_b)
        assert b_current is not None
        assert b_current.body == "Conv B draft."
