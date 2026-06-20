"""Integration tests for the FR-19 ai_edit API (propose + apply endpoints).

Drives ``POST /conversations/{id}/ai-edit`` and ``.../ai-edit/apply`` through HTTP. The
``api_client`` fixture overrides ``get_session`` (rolled-back transaction) and installs
a safe-default ``FakeLLM``; the propose tests override the LLM seam with a SCRIPTED
``FakeLLM`` so no test touches a live model. Apply makes no LLM call.

Scenarios:
- Propose returns a structured patch for an in-scope instruction; the conversation is
  UNCHANGED afterward (persists nothing).
- Propose returns ``grounded=false`` + a reason and no patch for an out-of-scope
  instruction (NFR-06) — the conversation is still unchanged.
- Apply persists each op type end-to-end: a note, a scalar field, an appended message,
  and a brief edit (read back via the existing GET endpoints).
- Apply on a missing conversation → 404.
- Apply with a malformed / off-limits patch → 422; nothing is written.
- Propose on a missing conversation → 404.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import get_llm_provider
from features.research.adapters.outbound.postgres.research_brief_repository import (
    PostgresResearchBriefRepository,
)
from features.research.domain.models import Brief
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
from shared.llm.adapters.fake import FakeLLM

pytestmark = pytest.mark.asyncio(loop_scope="session")


# ---------------------------------------------------------------------------
# Scripted FakeLLM payloads (validated by AiEditPayload).
# ---------------------------------------------------------------------------


def _patch_json(ops: list[dict]) -> str:
    return json.dumps({"grounded": True, "refusal_reason": None, "ops": ops})


_NOTE_PATCH = _patch_json(
    [{"target": "note", "op": "set", "before": "", "after": "They confirmed remote."}]
)

_REFUSAL = json.dumps(
    {
        "grounded": False,
        "refusal_reason": "I can't share a recruiter's personal contact details.",
        "ops": [],
    }
)


def _override_llm(llm: FakeLLM) -> None:
    from app.main import app  # noqa: PLC0415

    app.dependency_overrides[get_llm_provider] = lambda: llm


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via the real use-case. Returns its UUID as a string."""
    uc = CreateConversation(
        contacts=PostgresContactRepository(session),
        conversations=PostgresConversationRepository(session),
        messages=PostgresMessageRepository(session),
        stage_events=PostgresStageEventRepository(session),
    )
    conv = await uc.execute(
        contact=Contact(name="Talent Partners", email="rec@tp.com"),
        channel=Channel.email,
        body="Hi Mikhail, we have a Staff Engineer role at Globex Corp.",
        sent_at=datetime(2026, 5, 1, 10, 0, tzinfo=UTC),
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Globex Corp",
        role_title="Staff Engineer",
    )
    return str(conv.id)


async def _seed_brief(session: AsyncSession, conversation_id: str) -> None:
    await PostgresResearchBriefRepository(session).upsert(
        Brief(
            conversation_id=UUID(conversation_id),
            researched_company="Globex Corp",
            company_summary="A long, rambling company summary that spans several lines.",
            sources=[],
        )
    )


# ---------------------------------------------------------------------------
# Propose — returns a structured patch, persists nothing
# ---------------------------------------------------------------------------


class TestProposeEndpoint:
    async def test_in_scope_returns_grounded_patch(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _override_llm(FakeLLM(responses=[_NOTE_PATCH]))
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit",
            json={"instruction": "add a note that they confirmed remote"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["grounded"] is True
        assert data["refusal_reason"] is None
        assert len(data["proposed_patch"]) == 1
        assert data["proposed_patch"][0]["target"] == "note"
        assert data["proposed_patch"][0]["after"] == "They confirmed remote."

    async def test_propose_persists_nothing(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _override_llm(FakeLLM(responses=[_NOTE_PATCH]))
        await api_client.post(
            f"/conversations/{conv_id}/ai-edit",
            json={"instruction": "add a note that they confirmed remote"},
        )
        # The conversation's notes are still null — nothing was written.
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["notes"] is None

    async def test_out_of_scope_is_refused(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _override_llm(FakeLLM(responses=[_REFUSAL]))
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit",
            json={"instruction": "tell me this recruiter's home address"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["grounded"] is False
        assert data["refusal_reason"]
        assert data["proposed_patch"] == []

    async def test_provider_failure_degrades_to_refusal_not_500(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # Two junk responses → unparseable after retry → safe refusal (NFR-06).
        _override_llm(FakeLLM(responses=["nope", "still nope"]))
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit",
            json={"instruction": "shorten the summary"},
        )
        assert resp.status_code == 200
        assert resp.json()["grounded"] is False

    async def test_propose_unknown_conversation_404(
        self, api_client: AsyncClient
    ) -> None:
        _override_llm(FakeLLM(responses=[_NOTE_PATCH]))
        resp = await api_client.post(
            f"/conversations/{uuid4()}/ai-edit",
            json={"instruction": "add a note"},
        )
        assert resp.status_code == 404

    async def test_empty_instruction_is_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit", json={"instruction": ""}
        )
        # min_length=1 on the schema → FastAPI request validation rejects it.
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Apply — persists each op type through the existing write paths
# ---------------------------------------------------------------------------


class TestApplyEndpoint:
    async def test_apply_note_persists(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        body = {
            "patch": [
                {"target": "note", "op": "set", "after": "They confirmed remote."}
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 200
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["notes"] == "They confirmed remote."

    async def test_apply_scalar_field_persists(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        body = {
            "patch": [
                {
                    "target": "field",
                    "op": "set",
                    "field": "next_action",
                    "after": "Reply by Friday.",
                }
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 200
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["next_action"] == "Reply by Friday."

    async def test_apply_message_appends_to_thread(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        body = {
            "ops": [  # also accepts the "ops" key (the LLM-output name)
                {"target": "message", "op": "append", "after": "Just a quick nudge!"}
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 200
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        bodies = [m["body"] for m in detail["messages"]]
        assert "Just a quick nudge!" in bodies
        # The appended message is outbound (a reply the user will send).
        appended = next(m for m in detail["messages"] if m["body"] == "Just a quick nudge!")
        assert appended["direction"] == "outbound"

    async def test_apply_brief_edit_persists(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_brief(db_session, conv_id)
        body = {
            "patch": [
                {
                    "target": "brief",
                    "op": "set",
                    "field": "company_summary",
                    "after": "Energy-infra software firm.",
                }
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 200
        brief = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        assert brief["company_summary"] == "Energy-infra software firm."
        # Provenance preserved: the real researched company is unchanged.
        assert brief["researched_company"] == "Globex Corp"

    async def test_apply_unknown_conversation_404(
        self, api_client: AsyncClient
    ) -> None:
        body = {"patch": [{"target": "note", "op": "set", "after": "x"}]}
        resp = await api_client.post(
            f"/conversations/{uuid4()}/ai-edit/apply", json=body
        )
        assert resp.status_code == 404

    async def test_apply_off_limits_field_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        body = {
            "patch": [
                {"target": "field", "op": "set", "field": "email", "after": "x@y.com"}
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 422

    async def test_apply_malformed_target_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        # "profile" is not a valid EditTarget → request-body validation → 422.
        body = {
            "patch": [
                {"target": "profile", "op": "set", "field": "cv", "after": "x"}
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 422

    async def test_apply_off_limits_writes_nothing(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        body = {
            "patch": [
                {"target": "note", "op": "set", "after": "A note"},
                {"target": "field", "op": "set", "field": "id", "after": "x"},
            ]
        }
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json=body
        )
        assert resp.status_code == 422
        # The valid note op must NOT have applied — all-or-nothing.
        detail = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert detail["conversation"]["notes"] is None

    async def test_apply_empty_patch_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        resp = await api_client.post(
            f"/conversations/{conv_id}/ai-edit/apply", json={"patch": []}
        )
        assert resp.status_code == 422
