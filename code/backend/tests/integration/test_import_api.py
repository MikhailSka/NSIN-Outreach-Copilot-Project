"""Integration tests for the staged Gmail import API (FR-02 / ADR-014).

Drives ``POST /intake/gmail/import/{load,triage,analyze}`` + ``GET …/status`` end to
end with a ``FakeMail`` (two messages: one recruitment, one invoice) and a
content-routing ``FakeLLM``, asserting the three stages move rows through the staging
table and that finishing the import flips ``gmail_backfilled`` (the cursor is set).
"""

import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import shared.db.engine as _engine_mod
from app.composition import (
    get_llm_provider,
    get_mail_provider,
    get_triage_llm_provider,
)
from app.main import app
from shared.db.models.app_settings import AppSettings
from shared.llm.adapters.fake import FakeLLM
from shared.mail.adapters.fake import FakeMail
from shared.mail.port import RawMail

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
_RECRUITMENT_BODY = "Hi, we have a Staff Engineer role at Globex and would love to chat."
_INVOICE_BODY = "Invoice #4242 from the marketplace is due on the 30th."


def _mailbox() -> list[RawMail]:
    return [
        RawMail(
            external_id="imp-rec-1",
            from_address="recruiter@globex.example",
            subject="Staff Engineer role",
            body=_RECRUITMENT_BODY,
            received_at=_NOW,
        ),
        RawMail(
            external_id="imp-inv-1",
            from_address="billing@marketplace.example",
            subject="Your invoice",
            body=_INVOICE_BODY,
            received_at=_NOW,
        ),
    ]


def _routing_handler() -> Callable[[str], str]:
    def handler(prompt: str) -> str:
        if "relevance gate" in prompt:
            if _INVOICE_BODY in prompt:
                return json.dumps(
                    {"is_recruitment": False, "category": "invoice", "confidence": 0.97}
                )
            return json.dumps(
                {"is_recruitment": True, "category": "recruitment", "confidence": 0.93}
            )
        if "information-extraction engine" in prompt:
            return json.dumps(
                {
                    "hiring_company": "Globex",
                    "recruiter_company": None,
                    "is_via_agency": False,
                    "role_title": "Staff Engineer",
                    "recruiter_name": None,
                    "seniority": "senior",
                    "employment_type": None,
                    "location": None,
                    "remote": None,
                    "compensation": None,
                    "tech_stack": [],
                    "key_points": ["Staff Engineer role at Globex"],
                    "job_url": None,
                    "intent": "new_role",
                    "summary": "Staff Engineer role at Globex.",
                    "confidence": {"hiring_company": 0.9},
                }
            )
        if "research assistant" in prompt:
            return json.dumps(
                {
                    "company_summary": "Globex builds widgets.",
                    "company_size": None,
                    "news": [],
                    "position_requirements": [],
                    "position_responsibilities": [],
                    "relevance_notes": None,
                    "fit_flags": [],
                }
            )
        if "outreach copilot" in prompt:
            return json.dumps({"body": "Thanks for reaching out.", "included_points": []})
        return "{}"

    return handler


@pytest_asyncio.fixture(loop_scope="session")
async def import_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    # A connected account always has a settings row (the token lives on it).
    db_session.add(AppSettings(gmail_token='{"token": "seeded"}'))
    await db_session.flush()

    fake_mail = FakeMail(messages=_mailbox())
    app.dependency_overrides[_engine_mod.get_session] = _override_get_session
    app.dependency_overrides[get_mail_provider] = lambda: fake_mail
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
        handler=_routing_handler()
    )
    # Triage uses its own (cheap) provider seam — override it too, else it resolves a
    # real provider and the routing FakeLLM never sees the classification prompt.
    app.dependency_overrides[get_triage_llm_provider] = lambda: FakeLLM(
        handler=_routing_handler()
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.pop(_engine_mod.get_session, None)
    app.dependency_overrides.pop(get_mail_provider, None)
    app.dependency_overrides.pop(get_llm_provider, None)
    app.dependency_overrides.pop(get_triage_llm_provider, None)


class TestStagedImport:
    async def test_load_stages_raw_without_ai(self, import_client: AsyncClient) -> None:
        body = (
            await import_client.post(
                "/intake/gmail/import/load", json={"limit": 2}
            )
        ).json()
        assert body["loaded"] == 2
        assert body["done"] is True

        status = (await import_client.get("/intake/gmail/import/status")).json()
        assert status["pending"] == 2
        assert status["analyzed"] == 0

    async def test_full_pipeline_load_triage_analyze(
        self, import_client: AsyncClient
    ) -> None:
        await import_client.post("/intake/gmail/import/load", json={"limit": 2})

        # batch_size=2 triages both staged rows in one call (the default is 1 so each
        # request stays short on a slow model; the client loops it).
        triage = (
            await import_client.post(
                "/intake/gmail/import/triage", json={"batch_size": 2}
            )
        ).json()
        assert triage["counts"]["relevant"] == 1
        assert triage["counts"]["not_relevant"] == 1
        assert triage["counts"]["pending"] == 0
        assert triage["done"] is False  # one relevant row still to analyze

        analyze = (await import_client.post("/intake/gmail/import/analyze")).json()
        assert analyze["processed"] == 1
        assert analyze["counts"]["analyzed"] == 1
        assert analyze["done"] is True

        # The recruitment message became a tracked conversation.
        convs = (await import_client.get("/conversations")).json()
        assert convs["total"] == 1

        # Finishing the import set the cursor → gmail_backfilled flips true.
        settings = (await import_client.get("/settings")).json()
        assert settings["gmail_backfilled"] is True

    async def test_load_requires_connected_gmail(
        self, api_client: AsyncClient
    ) -> None:
        # The base api_client does NOT override get_mail_provider → real 503 path.
        resp = await api_client.post("/intake/gmail/import/load", json={"limit": 50})
        assert resp.status_code == 503
