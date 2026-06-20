"""Integration tests for the pipeline behind ``POST /messages`` (Inc 10 / ADR-006).

As of ADR-006 the pipeline runs on a BACKGROUND task off the request: ``POST
/messages`` persists the conversation, marks it ``analysis_status="analyzing"``, and
schedules the pipeline, returning 201 at once. These tests drive the FULL pipeline
(extract → research → draft) by patching the scheduler so the orchestrator runs on the
test's session (the production runner opens its own fresh session, which a rolled-back
test transaction can't observe) and awaiting the returned task deterministically.

Scenarios:
- Happy path: a scripted ``FakeLLM`` (extraction → brief → draft JSON) plus a
  ``FakeWebResearch`` with one source, an ACTIVE profile seeded → ``POST /messages``
  201; driving the scheduled task persists extraction + brief + draft and flips status
  to ``"ready"``.
- Degradation (NFR-04): the LLM returns junk so extraction fails → ``POST /messages``
  is STILL 201, the conversation + message are retained, GET extraction is 404 (nothing
  fabricated, no 500), and the run still ends ``"ready"`` (the pipeline degrades; only
  an infra crash is ``"failed"``).
"""

from __future__ import annotations

import asyncio
import json

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_conversation_repository, make_pipeline_orchestrator
from features.profile.adapters.outbound.postgres.profile_repository import (
    SqlProfileRepository,
)
from features.profile.domain.models import Profile
from features.research.domain.models import WebSource
from shared.db.enums import ProfileFormat
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.research_fakes import FakeWebResearch

pytestmark = pytest.mark.asyncio(loop_scope="session")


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
            "Backend Engineer role at Globex Corp. My background in Python and "
            "FastAPI lines up well with what you described.\n\nHappy to chat.\n\nBest,\nMikhail"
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
    """Patch ``schedule_pipeline`` to run the orchestrator on the test's session.

    Mirrors the real contract (returns the awaitable task) but runs over the test's
    rolled-back ``db_session`` and writes the final ``"ready"`` status, so a test can
    await the box's task and then assert the persisted artefacts + status.
    """
    from orchestrator.adapters.inbound.http import router as router_mod
    from orchestrator.background import STATUS_READY

    box: dict[str, object] = {}

    async def _run_on_test_session(conversation_id: object) -> None:
        orchestrator = await make_pipeline_orchestrator(db_session, llm, web)
        await orchestrator.run(conversation_id=conversation_id)
        await make_conversation_repository(db_session).set_analysis_status(
            conversation_id, STATUS_READY
        )

    def _fake_schedule(conversation_id: object) -> asyncio.Task[None]:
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


_PASTE = {
    "body": (
        "Hi Mikhail,\n\nWe're hiring a Staff Backend Engineer for our client "
        "Globex Corp. Fully remote, Python/FastAPI. Interested?"
    ),
    "sender_name": "Talent Partners",
    "sender_email": "rec@talentpartners.com",
    "job_url": "https://jobs.globex.com/staff-be",
}


# ---------------------------------------------------------------------------
# Happy path — the full pipeline persists extraction + brief + draft.
# ---------------------------------------------------------------------------


class TestPipelineHappyPath:
    async def _run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> str:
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
        resp = await api_client.post("/messages", json=_PASTE)
        assert resp.status_code == 201
        conv_id = resp.json()["conversation_id"]
        # Drive the scheduled background pipeline deterministically.
        await box["run"]()  # type: ignore[misc, operator]
        return conv_id

    async def test_post_returns_201(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        await self._run(api_client, db_session, monkeypatch)

    async def test_status_becomes_ready(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"

    async def test_conversation_retrievable(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}")
        assert resp.status_code == 200

    async def test_extraction_persisted_with_fields(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/extraction")
        assert resp.status_code == 200
        data = resp.json()
        assert data["hiring_company"] == "Globex Corp"
        assert data["role_title"] == "Staff Backend Engineer"
        assert data["is_via_agency"] is True

    async def test_brief_persisted_and_targets_client(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/brief")
        assert resp.status_code == 200
        data = resp.json()
        # Agency rule: research the CLIENT (hiring_company), not the agency.
        assert data["researched_company"] == "Globex Corp"
        assert "Python" in data["position_requirements"]

    async def test_brief_carries_real_web_source(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        data = (await api_client.get(f"/conversations/{conv_id}/brief")).json()
        urls = {s["url"] for s in data["sources"]}
        assert "https://globex.com/about" in urls

    async def test_draft_persisted(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/draft")
        assert resp.status_code == 200
        data = resp.json()
        assert "Globex Corp" in data["body"]
        assert data["is_current"] is True


# ---------------------------------------------------------------------------
# Degradation — extraction fails; conversation retained, nothing fabricated.
# ---------------------------------------------------------------------------


class TestPipelineDegradation:
    async def _run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> tuple[int, str]:
        await _seed_active_profile(db_session)
        # Two junk responses → extraction fails validation after its one retry.
        box = _patch_scheduler(
            monkeypatch,
            db_session,
            llm=FakeLLM(responses=["bad", "bad"]),
            web=FakeWebResearch(),
        )
        resp = await api_client.post("/messages", json=_PASTE)
        conv_id = resp.json().get("conversation_id", "")
        await box["run"]()  # type: ignore[misc, operator]
        return resp.status_code, conv_id

    async def test_post_still_returns_201(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        status, _ = await self._run(api_client, db_session, monkeypatch)
        assert status == 201

    async def test_conversation_retained(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _, conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}")
        assert resp.status_code == 200

    async def test_message_retained_verbatim(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _, conv_id = await self._run(api_client, db_session, monkeypatch)
        data = (await api_client.get(f"/conversations/{conv_id}")).json()
        assert len(data["messages"]) == 1
        assert data["messages"][0]["body"] == _PASTE["body"]

    async def test_extraction_is_404_not_fabricated(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _, conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/extraction")
        # Nothing stored as a guess → 404, NOT a 500 and NOT a fabricated row.
        assert resp.status_code == 404

    async def test_no_draft_when_extraction_failed(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _, conv_id = await self._run(api_client, db_session, monkeypatch)
        resp = await api_client.get(f"/conversations/{conv_id}/draft")
        assert resp.status_code == 404

    async def test_status_still_ready_after_degraded_run(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # The pipeline degrades gracefully — a degraded stage is not an infra crash,
        # so the run still ends "ready" (only an infra-level crash is "failed").
        _, conv_id = await self._run(api_client, db_session, monkeypatch)
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"
