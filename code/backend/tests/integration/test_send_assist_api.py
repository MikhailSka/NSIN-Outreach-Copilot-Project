"""Integration tests for the FR-15 send-assist API (+ draft edit + tone regenerate).

Uses the ``api_client`` + ``db_session`` fixtures from conftest; every test runs
inside a rolled-back transaction.

Endpoints under test:
- ``POST /conversations/{id}/send`` {final_body} → 200; appends an outbound
  message, clears ``needs_response``, advances stage new → replied with a new
  stage_event (verified via GET /conversations/{id}).
- ``PATCH /conversations/{id}/draft`` {edited_body} → 200; GET .../draft reflects
  ``edited_body`` + ``edited_by_user=true``.
- ``POST /conversations/{id}/draft/regenerate`` {tone} → 200 with the new draft
  (tone honoured), driven by an overridden FakeLLM and a seeded active profile +
  extraction.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from features.drafting.adapters.outbound.postgres.draft_repository import (
    PostgresDraftRepository,
)
from features.drafting.domain.models import Draft
from features.extraction.adapters.outbound.postgres.extraction_repository import (
    PostgresExtractionRepository,
)
from features.extraction.domain.models import Extraction
from features.profile.adapters.outbound.postgres.profile_repository import (
    SqlProfileRepository,
)
from features.profile.domain.models import Profile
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
from shared.db.enums import Channel, Direction, MessageSource, ProfileFormat

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via the real use-case. Returns UUID as string."""
    uc = CreateConversation(
        contacts=PostgresContactRepository(session),
        conversations=PostgresConversationRepository(session),
        messages=PostgresMessageRepository(session),
        stage_events=PostgresStageEventRepository(session),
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
) -> Draft:
    repo = PostgresDraftRepository(session)
    return await repo.add(
        Draft(
            conversation_id=UUID(conversation_id),
            body=body,
            is_current=True,
            edited_by_user=False,
        )
    )


async def _seed_active_profile(session: AsyncSession) -> None:
    repo = SqlProfileRepository(session)
    await repo.add(
        Profile(
            filename="cv.pdf",
            fmt=ProfileFormat.pdf,
            raw_text="5 years Python. Built REST APIs with FastAPI and PostgreSQL.",
            is_active=True,
        )
    )


async def _seed_extraction(session: AsyncSession, conversation_id: str) -> None:
    repo = PostgresExtractionRepository(session)
    await repo.upsert(
        Extraction(
            conversation_id=UUID(conversation_id),
            hiring_company="Globex Corp",
            role_title="Staff Engineer",
            key_points=["Backend-heavy role"],
            summary="Staff Engineer role at Globex Corp.",
            confidence={},
        )
    )


# ---------------------------------------------------------------------------
# POST /conversations/{id}/send  (FR-15 mark-sent)
# ---------------------------------------------------------------------------


class TestSendEndpoint:
    async def test_send_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        resp = await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "My final reply."}
        )
        assert resp.status_code == 200

    async def test_send_returns_replied_stage(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        data = (
            await api_client.post(
                f"/conversations/{conv_id}/send",
                json={"final_body": "My final reply."},
            )
        ).json()
        assert data["stage"] == "replied"

    async def test_send_clears_needs_response_in_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        data = (
            await api_client.post(
                f"/conversations/{conv_id}/send",
                json={"final_body": "My final reply."},
            )
        ).json()
        assert data["needs_response"] is False

    async def test_get_shows_outbound_message_appended(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        await api_client.post(
            f"/conversations/{conv_id}/send",
            json={"final_body": "My final outbound reply."},
        )

        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        outbound = [
            m for m in detail["messages"] if m["direction"] == "outbound"
        ]
        assert len(outbound) == 1
        assert outbound[0]["body"] == "My final outbound reply."

    async def test_get_shows_needs_response_false(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "Reply."}
        )
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["needs_response"] is False

    async def test_get_shows_stage_replied(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "Reply."}
        )
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["stage"] == "replied"

    async def test_get_shows_new_stage_event(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        # Before send: exactly one stage_event (None → new) from CreateConversation.
        before = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert len(before["stage_events"]) == 1

        await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "Reply."}
        )
        after = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert len(after["stage_events"]) == 2
        latest = after["stage_events"][-1]
        assert latest["from_stage"] == "new"
        assert latest["to_stage"] == "replied"

    async def test_send_idempotent_same_body(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """FR-15: marking the same body sent twice does not duplicate the outbound."""
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "Same body."}
        )
        await api_client.post(
            f"/conversations/{conv_id}/send", json={"final_body": "Same body."}
        )

        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        outbound = [
            m for m in detail["messages"] if m["direction"] == "outbound"
        ]
        assert len(outbound) == 1

    async def test_send_unknown_conversation_404(
        self, api_client: AsyncClient
    ) -> None:
        resp = await api_client.post(
            f"/conversations/{uuid4()}/send", json={"final_body": "Reply."}
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /conversations/{id}/draft  (FR-15 draft edit)
# ---------------------------------------------------------------------------


class TestEditDraftEndpoint:
    async def test_patch_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        resp = await api_client.patch(
            f"/conversations/{conv_id}/draft",
            json={"edited_body": "My edited reply."},
        )
        assert resp.status_code == 200

    async def test_patch_returns_edited_body(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id)
        data = (
            await api_client.patch(
                f"/conversations/{conv_id}/draft",
                json={"edited_body": "My edited reply."},
            )
        ).json()
        assert data["edited_body"] == "My edited reply."
        assert data["edited_by_user"] is True

    async def test_get_draft_reflects_edit(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_draft(db_session, conv_id, body="Original generated body.")
        await api_client.patch(
            f"/conversations/{conv_id}/draft",
            json={"edited_body": "Edited via the API."},
        )

        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["edited_body"] == "Edited via the API."
        assert data["edited_by_user"] is True
        # FR-15: the original generated body is preserved.
        assert data["body"] == "Original generated body."

    async def test_patch_unknown_conversation_404(
        self, api_client: AsyncClient
    ) -> None:
        resp = await api_client.patch(
            f"/conversations/{uuid4()}/draft", json={"edited_body": "Edit."}
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /conversations/{id}/draft/regenerate  (FR-07 regenerate, FR-15 UI)
# ---------------------------------------------------------------------------


class TestRegenerateDraftEndpoint:
    async def test_regenerate_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        await _seed_extraction(db_session, conv_id)
        await _seed_draft(db_session, conv_id, body="Old draft body.")

        from app.composition import get_llm_provider
        from app.main import app
        from shared.llm.adapters.fake import FakeLLM

        app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
            responses=['{"body":"regenerated","included_points":[]}']
        )
        try:
            resp = await api_client.post(
                f"/conversations/{conv_id}/draft/regenerate",
                json={"tone": "formal"},
            )
        finally:
            app.dependency_overrides.pop(get_llm_provider, None)
        assert resp.status_code == 200

    async def test_regenerate_returns_new_body_and_tone(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        await _seed_extraction(db_session, conv_id)
        await _seed_draft(db_session, conv_id, body="Old draft body.")

        from app.composition import get_llm_provider
        from app.main import app
        from shared.llm.adapters.fake import FakeLLM

        app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
            responses=['{"body":"regenerated","included_points":[]}']
        )
        try:
            data = (
                await api_client.post(
                    f"/conversations/{conv_id}/draft/regenerate",
                    json={"tone": "formal"},
                )
            ).json()
        finally:
            app.dependency_overrides.pop(get_llm_provider, None)
        assert data["body"] == "regenerated"
        assert data["tone"] == "formal"

    async def test_regenerate_persists_as_current_draft(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        await _seed_extraction(db_session, conv_id)
        await _seed_draft(db_session, conv_id, body="Old draft body.")

        from app.composition import get_llm_provider
        from app.main import app
        from shared.llm.adapters.fake import FakeLLM

        app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
            responses=['{"body":"regenerated","included_points":[]}']
        )
        try:
            await api_client.post(
                f"/conversations/{conv_id}/draft/regenerate",
                json={"tone": "formal"},
            )
        finally:
            app.dependency_overrides.pop(get_llm_provider, None)

        # The current draft (GET) is now the regenerated one.
        data = (await api_client.get(f"/conversations/{conv_id}/draft")).json()
        assert data["body"] == "regenerated"
        assert data["tone"] == "formal"

    async def test_regenerate_without_profile_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """GenerateDraft guards on a missing profile → ValidationError → 422."""
        conv_id = await _seed_conversation(db_session)
        await _seed_extraction(db_session, conv_id)
        # No active profile seeded.

        from app.composition import get_llm_provider
        from app.main import app
        from shared.llm.adapters.fake import FakeLLM

        app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
            responses=['{"body":"regenerated","included_points":[]}']
        )
        try:
            resp = await api_client.post(
                f"/conversations/{conv_id}/draft/regenerate",
                json={"tone": "formal"},
            )
        finally:
            app.dependency_overrides.pop(get_llm_provider, None)
        assert resp.status_code == 422
