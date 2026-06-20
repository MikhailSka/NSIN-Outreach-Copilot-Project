"""Integration tests for the (re)analyze endpoint (RW-1 / ADR-006 asynchronous).

Powers the "(re)run analysis on a conversation" UI affordance. As of ADR-006 the
endpoint SCHEDULES the pipeline on a background task and returns 202 immediately with
``{conversation_id, status:"analyzing"}`` instead of running it synchronously. These
tests drive the scheduled pipeline by patching the scheduler to run the orchestrator on
the test's session (the production runner opens its own fresh session, which a
rolled-back test transaction can't observe) and awaiting the returned task.

Uses the ``api_client`` + ``db_session`` fixtures. The happy path uses a
content-routing ``FakeLLM(handler=...)`` returning valid extraction / brief / draft JSON
keyed on the prompt, so the order of calls does not matter.

Scenarios:
- 202 + ``status:"analyzing"`` on schedule; the conversation is retained.
- Driving the task with a scripted fake + ACTIVE profile flips status to ``"ready"`` and
  populates extraction / brief / draft.
- Degradation (NFR-04): the default junk ``FakeLLM()`` → extraction stays 404 (nothing
  fabricated, no 500) and the run still ends ``"ready"`` (only an infra crash is failed).
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_conversation_repository, make_pipeline_orchestrator
from features.profile.adapters.outbound.postgres.profile_repository import (
    SqlProfileRepository,
)
from features.profile.domain.models import Profile
from features.research.domain.models import WebSource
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
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.research_fakes import FakeWebResearch

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Scripted fake LLM payloads (validated by the FR-05/06/07 schemas).
# ---------------------------------------------------------------------------

_EXTRACTION_JSON = json.dumps(
    {
        "hiring_company": "Globex Corp",
        "recruiter_company": "Talent Partners",
        "is_via_agency": True,
        "role_title": "Staff Backend Engineer",
        "key_points": ["Fully remote", "Python + FastAPI"],
        "job_url": "https://jobs.globex.com/staff-be",
        "summary": "Staff backend role at Globex via agency.",
    }
)

_BRIEF_JSON = json.dumps(
    {
        "company_summary": "Globex Corp builds energy infrastructure software.",
        "company_size": "1000-5000",
        "news": ["Globex named Best Employer 2025."],
        "position_requirements": ["Python", "FastAPI", "PostgreSQL"],
        "position_responsibilities": ["Own the API platform"],
        "relevance_notes": "Strong Python + FastAPI match.",
        "fit_flags": [],
    }
)

_DRAFT_JSON = json.dumps(
    {
        "body": (
            "Hi Talent Partners,\n\nThanks for reaching out about the Staff "
            "Backend Engineer role at Globex Corp. My Python and FastAPI "
            "background lines up well.\n\nHappy to chat.\n\nBest,\nMikhail"
        ),
        "included_points": ["Python", "FastAPI"],
    }
)


def _route_by_prompt(prompt: str) -> str:
    """Return the right JSON for each pipeline stage, keyed on the prompt text."""
    if "information-extraction engine" in prompt:
        return _EXTRACTION_JSON
    if "research assistant" in prompt:
        return _BRIEF_JSON
    if "outreach copilot" in prompt:
        return _DRAFT_JSON
    return "{}"


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation with one inbound recruiter message."""
    uc = CreateConversation(
        contacts=PostgresContactRepository(session),
        conversations=PostgresConversationRepository(session),
        messages=PostgresMessageRepository(session),
        stage_events=PostgresStageEventRepository(session),
    )
    conv = await uc.execute(
        contact=Contact(name="Talent Partners", email="rec@talentpartners.com"),
        channel=Channel.email,
        body=(
            "Hi Mikhail, we're hiring a Staff Backend Engineer for our client "
            "Globex Corp. Fully remote, Python/FastAPI. Interested?"
        ),
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
    )
    return str(conv.id)


async def _seed_active_profile(session: AsyncSession) -> Profile:
    """Persist an ACTIVE profile so drafting is not skipped."""
    repo = SqlProfileRepository(session)
    return await repo.add(
        Profile(
            filename="cv.pdf",
            fmt=ProfileFormat.pdf,
            raw_text="10 years of Python / FastAPI backend engineering.",
            is_active=True,
        )
    )


def _patch_scheduler(
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
    *,
    llm: object,
    web: object,
) -> dict[str, object]:
    """Patch ``schedule_pipeline`` to run the orchestrator on the test's session."""
    from orchestrator.adapters.inbound.http import router as router_mod
    from orchestrator.background import STATUS_READY

    box: dict[str, object] = {}

    async def _run_on_test_session(conversation_id: object) -> None:
        orchestrator = await make_pipeline_orchestrator(db_session, llm, web)
        await orchestrator.run(conversation_id=conversation_id)
        await make_conversation_repository(db_session).set_analysis_status(
            conversation_id, STATUS_READY
        )

    def _fake_schedule(conversation_id: object, **_kwargs: object) -> asyncio.Task[None]:
        # Defer the pipeline to run SEQUENTIALLY after the request (see
        # test_async_pipeline_api): a concurrent task on the shared test connection
        # raises "cannot use Connection.transaction() in a manually started
        # transaction". The test invokes ``box["run"]()`` once the POST completes.
        box["run"] = lambda: _run_on_test_session(conversation_id)

        async def _noop() -> None:
            return None

        return asyncio.create_task(_noop())

    monkeypatch.setattr(router_mod, "schedule_pipeline", _fake_schedule)
    return box


# ---------------------------------------------------------------------------
# Schedule — 202 + analyzing, conversation retained.
# ---------------------------------------------------------------------------


class TestAnalyzeSchedule:
    async def test_post_returns_202_with_analyzing(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _patch_scheduler(monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch())

        resp = await api_client.post(f"/conversations/{conv_id}/analyze")
        assert resp.status_code == 202
        data = resp.json()
        assert data["conversation_id"] == conv_id
        assert data["status"] == "analyzing"

    async def test_status_endpoint_reads_analyzing_before_run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _patch_scheduler(monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch())
        await api_client.post(f"/conversations/{conv_id}/analyze")
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "analyzing"


# ---------------------------------------------------------------------------
# Happy path — driving the scheduled pipeline populates the artefacts.
# ---------------------------------------------------------------------------


class TestAnalyzeHappyPath:
    async def _run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> str:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        box = _patch_scheduler(
            monkeypatch,
            db_session,
            llm=FakeLLM(handler=_route_by_prompt),
            web=FakeWebResearch(
                search_results=[
                    WebSource(
                        title="Globex — About",
                        url="https://globex.com/about",
                        snippet="Globex builds energy software.",
                    )
                ]
            ),
        )
        resp = await api_client.post(f"/conversations/{conv_id}/analyze")
        assert resp.status_code == 202
        await box["run"]()  # type: ignore[misc, operator]
        return conv_id

    async def test_status_becomes_ready(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"

    async def test_extraction_populated(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/extraction")
        assert resp.status_code == 200
        assert resp.json()["hiring_company"] == "Globex Corp"

    async def test_brief_populated(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/brief")
        assert resp.status_code == 200
        # Agency rule: research the CLIENT (hiring_company), not the agency.
        assert resp.json()["researched_company"] == "Globex Corp"

    async def test_draft_populated(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/draft")
        assert resp.status_code == 200
        assert "Globex Corp" in resp.json()["body"]


# ---------------------------------------------------------------------------
# Degradation — extraction fails; conversation retained, nothing fabricated.
# ---------------------------------------------------------------------------


class TestAnalyzeDegradation:
    async def _run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> str:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        # Default FakeLLM() returns junk ("FAKE_RESPONSE") → extraction fails
        # validation after its retry. Web stays empty.
        box = _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )
        resp = await api_client.post(f"/conversations/{conv_id}/analyze")
        assert resp.status_code == 202
        await box["run"]()  # type: ignore[misc, operator]
        return conv_id

    async def test_extraction_is_404_not_fabricated(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/extraction")
        # Nothing stored as a guess → 404, NOT a 500 and NOT a fabricated row.
        assert resp.status_code == 404

    async def test_status_still_ready(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"
