"""Integration tests for the ADR-006 ASYNCHRONOUS pipeline + persisted status.

The pipeline now runs on a background task off the request; ``POST /messages`` and
``POST /conversations/{id}/analyze`` return immediately after persisting
``analysis_status="analyzing"`` and scheduling it. These tests prove:

- ``POST /messages`` returns 201 immediately and the conversation reads
  ``analysis_status="analyzing"`` BEFORE the pipeline runs.
- Driving the scheduled pipeline (via a patched scheduler that runs the real
  orchestrator on the test's session) flips the status to ``"ready"`` and persists
  the artefacts — proving the same extract→research→draft work still happens.
- ``analysis_status`` is exposed on both the conversation detail read and the list
  read, and on the lightweight ``GET …/analysis-status`` poll endpoint.
- ``POST …/analyze`` returns 202 with ``{conversation_id, status:"analyzing"}`` and
  schedules the pipeline (the captured conversation is never lost).

Determinism: instead of relying on real background timing, each test PATCHES
``orchestrator.adapters.inbound.http.router.schedule_pipeline`` with a fake that runs
the orchestrator on the test's rolled-back ``db_session`` and returns the awaitable it
ran, so the test awaits completion explicitly. (The production ``schedule_pipeline``
opens its OWN fresh session, which a rolled-back test transaction can't observe; the
patch keeps the work on the test's session while exercising the real orchestrator +
status persistence.) The lower-level ``_run`` / ``_mark_failed`` behaviour is covered
by ``tests/unit/orchestrator/test_background.py``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    get_web_research,
    make_conversation_repository,
    make_pipeline_orchestrator,
)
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


# --- Scripted fake LLM payloads (validated by the FR-05/06/07 schemas) ---------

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
            "Backend Engineer role at Globex Corp.\n\nBest,\nMikhail"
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


_PASTE = {
    "body": (
        "Hi Mikhail,\n\nWe're hiring a Staff Backend Engineer for our client "
        "Globex Corp. Fully remote, Python/FastAPI. Interested?"
    ),
    "sender_name": "Talent Partners",
    "sender_email": "rec@talentpartners.com",
    "job_url": "https://jobs.globex.com/staff-be",
}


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


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation with one inbound recruiter message (for /analyze)."""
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


def _patch_scheduler(
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
    *,
    llm: object,
    web: object,
) -> dict[str, object]:
    """Patch the router's ``schedule_pipeline`` to run on the test's session.

    The fake mirrors the real contract — it RETURNS the awaitable task it created so a
    test can ``await`` it — but runs the orchestrator + final ``set_analysis_status``
    over the test's rolled-back ``db_session`` (which the production fresh-session
    runner could not see). Records the created task under ``box["task"]``.
    """
    import asyncio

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
        # Capture the pipeline work to run SEQUENTIALLY after the request returns,
        # NOT as a concurrent task. Production uses a fresh session; here we reuse
        # the test's rolled-back session, and a single asyncpg connection cannot be
        # driven by two coroutines at once (it raises "cannot use
        # Connection.transaction() in a manually started transaction"). The test
        # invokes ``box["run"]()`` once the POST has fully completed, then awaits it.
        box["run"] = lambda: _run_on_test_session(conversation_id)

        async def _noop() -> None:
            return None

        return asyncio.create_task(_noop())

    monkeypatch.setattr(router_mod, "schedule_pipeline", _fake_schedule)
    return box


# ---------------------------------------------------------------------------
# POST /messages — returns immediately, status "analyzing", then "ready".
# ---------------------------------------------------------------------------


class TestPostMessagesAsync:
    async def test_returns_201_immediately_and_sets_analyzing(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        await _seed_active_profile(db_session)
        _patch_scheduler(
            monkeypatch,
            db_session,
            llm=FakeLLM(handler=_route_by_prompt),
            web=FakeWebResearch(),
        )

        resp = await api_client.post("/messages", json=_PASTE)
        assert resp.status_code == 201
        conv_id = resp.json()["conversation_id"]

        # BEFORE driving the background task, the persisted status is "analyzing".
        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "analyzing"

    async def test_background_run_flips_status_to_ready_and_persists_artifacts(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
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

        conv_id = (await api_client.post("/messages", json=_PASTE)).json()[
            "conversation_id"
        ]

        # Drive the scheduled pipeline deterministically (no real timing).
        await box["run"]()  # type: ignore[misc, operator]

        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"

        # The same extract→research→draft work ran: the extraction is persisted.
        extraction = await api_client.get(f"/conversations/{conv_id}/extraction")
        assert extraction.status_code == 200
        assert extraction.json()["hiring_company"] == "Globex Corp"

    async def test_empty_body_still_422(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )
        resp = await api_client.post("/messages", json={"body": ""})
        assert resp.status_code == 422

    async def test_detail_read_exposes_analysis_status(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )
        conv_id = (await api_client.post("/messages", json=_PASTE)).json()[
            "conversation_id"
        ]
        detail = await api_client.get(f"/conversations/{conv_id}")
        assert detail.status_code == 200
        assert detail.json()["conversation"]["analysis_status"] == "analyzing"

    async def test_list_read_exposes_analysis_status(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )
        conv_id = (await api_client.post("/messages", json=_PASTE)).json()[
            "conversation_id"
        ]
        listed = await api_client.get("/conversations")
        assert listed.status_code == 200
        row = next(
            item for item in listed.json()["items"] if item["id"] == conv_id
        )
        assert row["analysis_status"] == "analyzing"


# ---------------------------------------------------------------------------
# POST /conversations/{id}/analyze — 202 + schedules, status "analyzing".
# ---------------------------------------------------------------------------


class TestAnalyzeAsync:
    async def test_returns_202_with_analyzing_status(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )

        resp = await api_client.post(f"/conversations/{conv_id}/analyze")
        assert resp.status_code == 202
        body = resp.json()
        assert body["conversation_id"] == conv_id
        assert body["status"] == "analyzing"

    async def test_analyze_drives_to_ready(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        await _seed_active_profile(db_session)
        box = _patch_scheduler(
            monkeypatch,
            db_session,
            llm=FakeLLM(handler=_route_by_prompt),
            web=FakeWebResearch(),
        )

        await api_client.post(f"/conversations/{conv_id}/analyze")
        await box["run"]()  # type: ignore[misc, operator]

        status_resp = await api_client.get(f"/conversations/{conv_id}/analysis-status")
        assert status_resp.json()["status"] == "ready"

    async def test_conversation_retained_after_schedule(
        self,
        api_client: AsyncClient,
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        conv_id = await _seed_conversation(db_session)
        _patch_scheduler(
            monkeypatch, db_session, llm=FakeLLM(), web=FakeWebResearch()
        )
        await api_client.post(f"/conversations/{conv_id}/analyze")
        # The captured conversation is never lost (NFR-04) — still readable.
        assert (await api_client.get(f"/conversations/{conv_id}")).status_code == 200


# ---------------------------------------------------------------------------
# GET /conversations/{id}/analysis-status — unknown id is 404.
# ---------------------------------------------------------------------------


class TestAnalysisStatusEndpoint:
    async def test_unknown_id_is_404(self, api_client: AsyncClient) -> None:
        resp = await api_client.get(
            "/conversations/00000000-0000-0000-0000-000000000000/analysis-status"
        )
        assert resp.status_code == 404

    async def test_keeps_get_web_research_seam_importable(self) -> None:
        # Guard: the background runner resolves the web adapter the same way the
        # request path does; this import must stay valid.
        assert get_web_research() is not None
