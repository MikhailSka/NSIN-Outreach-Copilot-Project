"""Integration tests for the FR-09/FR-10 conversation tracking API.

Uses the ``api_client`` + ``db_session`` fixtures from this module's conftest:
each test runs inside a rolled-back transaction so writes never bleed between
tests.

Scenarios:
- GET /conversations/{id} returns the thread and stage history after seeding
  via CreateConversation with real Postgres repos.
- PATCH /conversations/{id} to a new stage → 200 and a stage_event appears on
  a subsequent GET.
- PATCH /conversations/{id} to closed without outcome → 422.
- PATCH /conversations/{id} with notes → GET reflects the new notes.
- GET /conversations/{unknown-id} → 404.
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

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


def _make_repos(session: AsyncSession) -> tuple[
    PostgresContactRepository,
    PostgresConversationRepository,
    PostgresMessageRepository,
    PostgresStageEventRepository,
]:
    return (
        PostgresContactRepository(session),
        PostgresConversationRepository(session),
        PostgresMessageRepository(session),
        PostgresStageEventRepository(session),
    )


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via the real use-case backed by Postgres repos.
    Returns the conversation UUID as a string."""
    contacts, conversations, messages, stage_events = _make_repos(session)
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    contact = Contact(name="Test Recruiter", email=None)
    conv = await uc.execute(
        contact=contact,
        channel=Channel.email,
        body="Hi Mikhail, we have a role for you.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Staff Engineer",
    )
    return str(conv.id)


# ---------------------------------------------------------------------------
# GET /conversations/{id} — returns thread + stage history
# ---------------------------------------------------------------------------


class TestGetConversationDetail:
    async def test_get_existing_conversation_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        response = await api_client.get(f"/conversations/{conv_id}")
        assert response.status_code == 200

    async def test_get_returns_conversation_object(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert "conversation" in data
        assert data["conversation"]["id"] == conv_id

    async def test_get_returns_messages_list(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert "messages" in data
        assert isinstance(data["messages"], list)
        assert len(data["messages"]) == 1

    async def test_get_message_body_verbatim(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert data["messages"][0]["body"] == "Hi Mikhail, we have a role for you."

    async def test_get_returns_stage_events_list(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert "stage_events" in data
        assert isinstance(data["stage_events"], list)
        # CreateConversation writes exactly one creation event (None → new).
        assert len(data["stage_events"]) == 1

    async def test_get_creation_stage_event_from_stage_is_null(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        event = data["stage_events"][0]
        assert event["from_stage"] is None

    async def test_get_creation_stage_event_to_stage_is_new(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        event = data["stage_events"][0]
        assert event["to_stage"] == "new"

    async def test_get_unknown_id_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        import uuid

        response = await api_client.get(f"/conversations/{uuid.uuid4()}")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /conversations/{id} — stage change
# ---------------------------------------------------------------------------


class TestPatchConversationStageChange:
    async def test_patch_to_interview_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        response = await api_client.patch(
            f"/conversations/{conv_id}",
            json={"stage": "interview"},
        )
        assert response.status_code == 200

    async def test_patch_to_interview_response_has_updated_stage(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.patch(f"/conversations/{conv_id}", json={"stage": "interview"})
        ).json()
        assert data["stage"] == "interview"

    async def test_patch_to_interview_new_stage_event_appears_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.patch(f"/conversations/{conv_id}", json={"stage": "interview"})

        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        # Creation event (None→new) plus the new transition event.
        assert len(data["stage_events"]) == 2
        latest = data["stage_events"][-1]
        assert latest["from_stage"] == "new"
        assert latest["to_stage"] == "interview"

    async def test_patch_to_closed_without_outcome_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        response = await api_client.patch(
            f"/conversations/{conv_id}",
            json={"stage": "closed"},
        )
        assert response.status_code == 422

    async def test_patch_to_closed_with_outcome_won_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        response = await api_client.patch(
            f"/conversations/{conv_id}",
            json={"stage": "closed", "outcome": "won"},
        )
        assert response.status_code == 200

    async def test_patch_to_closed_with_won_sets_outcome_in_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.patch(
                f"/conversations/{conv_id}",
                json={"stage": "closed", "outcome": "won"},
            )
        ).json()
        assert data["outcome"] == "won"


# ---------------------------------------------------------------------------
# PATCH /conversations/{id} — notes and other fields
# ---------------------------------------------------------------------------


class TestPatchConversationFields:
    async def test_patch_notes_persists_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.patch(
            f"/conversations/{conv_id}",
            json={"notes": "Interesting role, follow up Friday"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert data["conversation"]["notes"] == "Interesting role, follow up Friday"

    async def test_patch_status_persists_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.patch(
            f"/conversations/{conv_id}",
            json={"status": "snoozed"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert data["conversation"]["status"] == "snoozed"

    async def test_patch_next_action_persists_on_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.patch(
            f"/conversations/{conv_id}",
            json={"next_action": "Reply by Thursday"},
        )
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert data["conversation"]["next_action"] == "Reply by Thursday"

    async def test_patch_notes_without_stage_does_not_add_stage_event(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.patch(f"/conversations/{conv_id}", json={"notes": "just a note"})

        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        # Only the creation event should be present.
        assert len(data["stage_events"]) == 1


# ---------------------------------------------------------------------------
# PATCH unknown id
# ---------------------------------------------------------------------------


class TestPatchConversationNotFound:
    async def test_patch_unknown_id_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        import uuid

        response = await api_client.patch(
            f"/conversations/{uuid.uuid4()}",
            json={"notes": "ghost"},
        )
        assert response.status_code == 404
