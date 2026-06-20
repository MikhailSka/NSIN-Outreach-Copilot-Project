"""Integration tests for the FR-09 conversation-notes API.

Powers the per-conversation notes panel: the user keeps MANY free-tagged notes on a
conversation. Each note is appended via ``NoteRepository.add`` (a single insert) and the
list returns newest-first; a note is removed by id.

Uses the ``api_client`` + ``db_session`` fixtures: each test runs inside a rolled-back
transaction so writes never bleed between tests. The integration DB is built via
``create_all`` so the ``conversation_notes`` table is present without running alembic.

Routes under test:
    GET    /conversations/{conversation_id}/notes
    POST   /conversations/{conversation_id}/notes
    DELETE /notes/{note_id}

Scenarios:
- POST a note → 200 and the response echoes the body + tags.
- GET lists the added note; with 2+ notes they come back newest-first.
- DELETE returns 204; a follow-up GET no longer lists it.
- POST with an empty body → 422 (the empty-body ValidationError maps to 422).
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


class TestAddNote:
    async def test_post_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/notes",
            json={"body": "Follow up next week", "tags": ["follow-up"]},
        )
        assert resp.status_code == 200

    async def test_response_echoes_body_and_tags(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.post(
                f"/conversations/{conv_id}/notes",
                json={"body": "Strong fit", "tags": ["fit", "priority"]},
            )
        ).json()
        assert data["conversation_id"] == conv_id
        assert data["body"] == "Strong fit"
        assert data["tags"] == ["fit", "priority"]
        assert data["id"] is not None
        assert data["created_at"] is not None

    async def test_tags_default_to_empty_list(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        data = (
            await api_client.post(
                f"/conversations/{conv_id}/notes", json={"body": "No tags"}
            )
        ).json()
        assert data["tags"] == []


class TestListNotes:
    async def test_get_includes_added_note(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.post(
            f"/conversations/{conv_id}/notes",
            json={"body": "Remember the comp ask", "tags": ["salary"]},
        )
        notes = (await api_client.get(f"/conversations/{conv_id}/notes")).json()
        assert any(
            n["body"] == "Remember the comp ask" and n["tags"] == ["salary"]
            for n in notes
        )

    async def test_empty_conversation_returns_empty_list(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        notes = (await api_client.get(f"/conversations/{conv_id}/notes")).json()
        assert notes == []

    async def test_lists_notes_newest_first(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await api_client.post(
            f"/conversations/{conv_id}/notes", json={"body": "First note"}
        )
        await api_client.post(
            f"/conversations/{conv_id}/notes", json={"body": "Second note"}
        )
        notes = (await api_client.get(f"/conversations/{conv_id}/notes")).json()
        assert len(notes) == 2
        # The endpoint orders by created_at DESC (newest first); verify the returned
        # order is non-increasing in created_at regardless of insert-timestamp ties.
        timestamps = [n["created_at"] for n in notes]
        assert timestamps == sorted(timestamps, reverse=True)


class TestDeleteNote:
    async def test_delete_returns_204_and_removes_note(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        created = (
            await api_client.post(
                f"/conversations/{conv_id}/notes", json={"body": "Delete me"}
            )
        ).json()
        note_id = created["id"]

        resp = await api_client.delete(f"/notes/{note_id}")
        assert resp.status_code == 204

        # A follow-up GET no longer lists the deleted note.
        notes = (await api_client.get(f"/conversations/{conv_id}/notes")).json()
        assert all(n["id"] != note_id for n in notes)


class TestAddNoteValidation:
    async def test_empty_body_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/notes", json={"body": ""}
        )
        assert resp.status_code == 422
