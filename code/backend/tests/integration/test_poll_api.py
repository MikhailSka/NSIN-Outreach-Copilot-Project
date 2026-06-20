"""Integration tests for ``POST /intake/poll`` (FR-02 Gmail auto-capture + FR-04).

Uses the ``api_client`` + ``db_session`` fixtures (each test runs inside a
rolled-back transaction). The mail provider seam is overridden with a ``FakeMail``
carrying one recruitment and one invoice message; the LLM seam is overridden with a
content-routing ``FakeLLM`` so the per-message pipeline calls (classify → extract →
research → draft for the recruitment message; classify only for the invoice) all
resolve deterministically regardless of call order.

Scenarios:
- First poll → 200, ``captured>=1`` (recruitment), ``discarded>=1`` (invoice — read
  and thrown away, never stored), ``skipped==0``; the recruitment conversation shows
  up in ``GET /conversations``.
- Second poll over the SAME mailbox → the stored recruitment message is ``skipped``
  (idempotent by external_id); the never-stored invoice is re-read and discarded
  again; no duplicate conversations.
- With the DEFAULT (no Gmail configured) mail provider → ``POST /intake/poll`` is 503.
"""

import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import shared.db.engine as _engine_mod
from app.composition import get_llm_provider, get_mail_provider
from app.main import app
from shared.llm.adapters.fake import FakeLLM
from shared.mail.adapters.fake import FakeMail
from shared.mail.port import RawMail

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)

_RECRUITMENT_BODY = (
    "Hi Mikhail, we have a Staff Engineer role at Globex and would love to chat."
)
_INVOICE_BODY = "Invoice #4242 from the marketplace is due on the 30th."


def _mailbox() -> list[RawMail]:
    return [
        RawMail(
            external_id="gmail-rec-1",
            from_address="recruiter@globex.example",
            subject="Staff Engineer role",
            body=_RECRUITMENT_BODY,
            received_at=_NOW,
        ),
        RawMail(
            external_id="gmail-inv-1",
            from_address="billing@marketplace.example",
            subject="Your invoice",
            body=_INVOICE_BODY,
            received_at=_NOW,
        ),
    ]


def _routing_handler() -> Callable[[str], str]:
    """Return JSON keyed on which prompt the pipeline is making.

    The relevance gate, extraction, research and drafting prompts each carry a
    distinctive instruction header, so we route on that rather than on call order
    (which differs per message: the recruitment message classifies THEN runs the
    full pipeline; the invoice classifies only).
    """

    def handler(prompt: str) -> str:
        if "relevance gate" in prompt:
            # Classifier: recruitment vs invoice, decided from the embedded body.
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
                    "position_requirements": ["Distributed systems"],
                    "position_responsibilities": [],
                    "relevance_notes": None,
                    "fit_flags": [],
                }
            )
        if "outreach copilot" in prompt:
            return json.dumps(
                {"body": "Thanks for reaching out — happy to chat.", "included_points": []}
            )
        # Any unrecognized prompt: empty JSON object (harmless degradation).
        return "{}"

    return handler


@pytest_asyncio.fixture(loop_scope="session")
async def poll_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """An ``api_client`` variant that also overrides the mail + LLM seams for poll.

    Mirrors the base ``api_client`` fixture (same rolled-back ``get_session``
    override) but additionally points ``get_mail_provider`` at a two-message
    ``FakeMail`` and ``get_llm_provider`` at the content-routing ``FakeLLM`` so the
    whole auto-capture pipeline runs deterministically off the network.
    """

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    fake_mail = FakeMail(messages=_mailbox(), cursor="cursor-after")
    app.dependency_overrides[_engine_mod.get_session] = _override_get_session
    app.dependency_overrides[get_mail_provider] = lambda: fake_mail
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
        handler=_routing_handler()
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.pop(_engine_mod.get_session, None)
    app.dependency_overrides.pop(get_mail_provider, None)
    app.dependency_overrides.pop(get_llm_provider, None)


class TestPollCapturesAndDiscards:
    async def test_returns_200(self, poll_client: AsyncClient) -> None:
        resp = await poll_client.post("/intake/poll")
        assert resp.status_code == 200

    async def test_counts(self, poll_client: AsyncClient) -> None:
        body = (await poll_client.post("/intake/poll")).json()
        assert body["captured"] >= 1
        assert body["discarded"] >= 1
        assert body["skipped"] == 0

    async def test_new_cursor_echoed(self, poll_client: AsyncClient) -> None:
        body = (await poll_client.post("/intake/poll")).json()
        assert body["new_cursor"] == "cursor-after"

    async def test_recruitment_in_conversations(self, poll_client: AsyncClient) -> None:
        await poll_client.post("/intake/poll")
        data = (await poll_client.get("/conversations")).json()
        assert data["total"] >= 1
        # The captured recruitment message opened a conversation.
        assert len(data["items"]) >= 1

    async def test_only_recruitment_conversation_opened(
        self, poll_client: AsyncClient
    ) -> None:
        await poll_client.post("/intake/poll")
        data = (await poll_client.get("/conversations")).json()
        # The invoice was discarded (not stored), so exactly one conversation exists.
        assert data["total"] == 1


class TestPollIsIdempotent:
    async def test_second_poll_skips_stored_discards_rest(
        self, poll_client: AsyncClient
    ) -> None:
        first = (await poll_client.post("/intake/poll")).json()
        assert first["skipped"] == 0

        # The recruitment message is stored → skipped on the re-poll; the invoice was
        # never stored → re-read and discarded again.
        second = (await poll_client.post("/intake/poll")).json()
        assert second["captured"] == 0
        assert second["skipped"] == 1
        assert second["discarded"] == 1

    async def test_no_duplicate_conversations(self, poll_client: AsyncClient) -> None:
        await poll_client.post("/intake/poll")
        await poll_client.post("/intake/poll")
        data = (await poll_client.get("/conversations")).json()
        assert data["total"] == 1


class TestIncrementalPersistsCursor:
    """ADR-014: an incremental ``POST /intake/poll`` advances the persisted cursor so
    ``gmail_backfilled`` flips true once at least one sync has run."""

    async def test_persists_cursor_and_flips_backfilled(
        self, poll_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # A connected account always has a settings row (the token lives on it); seed
        # one so the cursor store has somewhere to persist the resume point.
        from shared.db.models.app_settings import AppSettings

        db_session.add(AppSettings(gmail_token='{"token": "seeded"}'))
        await db_session.flush()

        before = (await poll_client.get("/settings")).json()
        assert before["gmail_connected"] is True
        assert before["gmail_backfilled"] is False

        await poll_client.post("/intake/poll")

        after = (await poll_client.get("/settings")).json()
        assert after["gmail_backfilled"] is True


class TestPollUnconfiguredReturns503:
    async def test_default_mail_provider_returns_503(
        self, api_client: AsyncClient
    ) -> None:
        """With Gmail NOT connected (no stored OAuth token), the endpoint must
        surface a clear 503 — not a 500. The base ``api_client`` fixture does NOT
        override ``get_mail_provider``, so the real ConfigurationError path is
        exercised against an empty settings row."""
        resp = await api_client.post("/intake/poll")
        assert resp.status_code == 503
