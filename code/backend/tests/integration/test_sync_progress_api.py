"""Integration tests for the BACKGROUND incremental sync API (FR-02 / ADR-014).

``POST /intake/sync/start`` schedules ``SyncMailbox`` on a background task and returns
immediately; ``GET /intake/sync/progress`` reports the in-memory ``SyncProgressStore``
snapshot — ``running`` while in flight, then ``done`` with the final counts (or an error
the background task recorded, e.g. Gmail not connected). These tests prove:

- ``POST /intake/sync/start`` returns 200 with ``{started: true}`` and the progress
  endpoint immediately reads ``running: true`` (the store was marked running on the
  request, BEFORE any message is routed).
- Driving the scheduled sync (via a patched scheduler that runs the real ``SyncMailbox``
  on the test's session + a two-message ``FakeMail``) advances the store and ends
  ``done, ok, processed == found`` with the right captured/discarded/skipped split, and
  the captured recruitment message becomes a tracked conversation.
- The blocking ``POST /intake/poll`` still works unchanged (regression guard).

Determinism mirrors ``test_async_pipeline_api.py``: the production ``schedule_sync`` opens
its OWN fresh session (which a rolled-back test transaction can't observe) and would run
concurrently with the request on the shared asyncpg connection (a single connection
cannot be driven by two coroutines at once). So we PATCH
``features.intake.adapters.inbound.http.router.schedule_sync`` with a fake that (a) marks
the store running like production and (b) captures the real sync work to run
SEQUENTIALLY on the test's ``db_session`` AFTER the POST returns; the test invokes
``box["run"]()`` then awaits it. The lower-level ``_run`` behaviour is the store's own
contract (``tests/unit/intake/test_sync_progress.py``).
"""

from __future__ import annotations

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
    get_sync_progress_store,
    make_sync_mailbox,
)
from app.main import app
from features.intake.application.sync_progress import SyncProgressStore
from features.intake.application.use_cases.poll_and_capture import SyncProgressReport
from shared.db.models.app_settings import AppSettings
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
            external_id="sync-rec-1",
            from_address="recruiter@globex.example",
            subject="Staff Engineer role",
            body=_RECRUITMENT_BODY,
            received_at=_NOW,
        ),
        RawMail(
            external_id="sync-inv-1",
            from_address="billing@marketplace.example",
            subject="Your invoice",
            body=_INVOICE_BODY,
            received_at=_NOW,
        ),
    ]


def _routing_handler() -> Callable[[str], str]:
    """JSON keyed on which pipeline prompt is being made (same shape as the poll test).

    The recruitment message classifies THEN runs the full pipeline; the invoice
    classifies only — so route on the prompt header, not call order.
    """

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
async def sync_client(
    db_session: AsyncSession,
) -> AsyncIterator[tuple[AsyncClient, SyncProgressStore]]:
    """An ``api_client`` variant for the background sync, with a FRESH progress store.

    Mirrors the base ``api_client`` (same rolled-back ``get_session`` override) but also
    points ``get_mail_provider`` at a two-message ``FakeMail``, ``get_llm_provider`` at
    the content-routing ``FakeLLM``, and ``get_sync_progress_store`` at a brand-new
    ``SyncProgressStore`` (so a test never sees progress left over from another). Yields
    the client + that store so the test can patch the scheduler to drive the real sync on
    the test session and then assert the store's snapshot. A connected account always has
    a settings row (the token lives on it), so we seed one for the cursor write.
    """

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    db_session.add(AppSettings(gmail_token='{"token": "seeded"}'))
    await db_session.flush()

    store = SyncProgressStore()
    fake_mail = FakeMail(messages=_mailbox(), cursor="cursor-after")
    app.dependency_overrides[_engine_mod.get_session] = _override_get_session
    app.dependency_overrides[get_mail_provider] = lambda: fake_mail
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
        handler=_routing_handler()
    )
    app.dependency_overrides[get_sync_progress_store] = lambda: store
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, store

    app.dependency_overrides.pop(_engine_mod.get_session, None)
    app.dependency_overrides.pop(get_mail_provider, None)
    app.dependency_overrides.pop(get_llm_provider, None)
    app.dependency_overrides.pop(get_sync_progress_store, None)


def _patch_scheduler(
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
    *,
    mail: FakeMail,
    llm: object,
    web: object,
) -> dict[str, object]:
    """Patch the router's ``schedule_sync`` to run the real sync on the test's session.

    The fake mirrors the real contract — it returns the awaitable task it created — but
    captures the actual ``SyncMailbox`` work (with a progress callback that advances the
    passed-in store) to run SEQUENTIALLY after the POST returns, on the test's
    rolled-back ``db_session`` (which the production fresh-session runner could not see).
    The test calls ``box["run"]()`` once the request has fully completed, then awaits it.
    """
    import asyncio

    from features.intake.adapters.inbound.http import router as router_mod

    box: dict[str, object] = {}

    async def _run_on_test_session(store: SyncProgressStore) -> None:
        def _on_progress(report: SyncProgressReport) -> None:
            store.advance(
                processed=report.processed,
                captured=report.captured,
                discarded=report.discarded,
                skipped=report.skipped,
                found=report.found,
            )

        sync = await make_sync_mailbox(db_session, llm, web, mail)
        result = await sync.execute(on_progress=_on_progress)
        store.finish(
            ok=True,
            captured=result.captured,
            discarded=result.discarded,
            skipped=result.skipped,
        )

    def _fake_schedule(store: SyncProgressStore) -> asyncio.Task[None]:
        box["run"] = lambda: _run_on_test_session(store)

        async def _noop() -> None:
            return None

        return asyncio.create_task(_noop())

    monkeypatch.setattr(router_mod, "schedule_sync", _fake_schedule)
    return box


class TestStartReturnsImmediately:
    async def test_start_returns_200_started_and_running(
        self,
        sync_client: tuple[AsyncClient, SyncProgressStore],
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        client, _store = sync_client
        _patch_scheduler(
            monkeypatch,
            db_session,
            mail=FakeMail(messages=_mailbox(), cursor="cursor-after"),
            llm=FakeLLM(handler=_routing_handler()),
            web=object(),
        )

        resp = await client.post("/intake/sync/start")
        assert resp.status_code == 200
        assert resp.json()["started"] is True

        # The store was marked running on the request, BEFORE any message is routed, so
        # the very first progress poll already shows an active sync (indeterminate bar).
        progress = (await client.get("/intake/sync/progress")).json()
        assert progress["running"] is True
        assert progress["done"] is False
        assert progress["processed"] == 0

    async def test_double_start_while_running_is_a_noop(
        self,
        sync_client: tuple[AsyncClient, SyncProgressStore],
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        client, _store = sync_client
        _patch_scheduler(
            monkeypatch,
            db_session,
            mail=FakeMail(messages=_mailbox(), cursor="cursor-after"),
            llm=FakeLLM(handler=_routing_handler()),
            web=object(),
        )

        first = (await client.post("/intake/sync/start")).json()
        assert first["started"] is True

        # A second start while the first is still running must NOT spawn a second task
        # (which would clobber the in-flight sync's progress) — it's a no-op.
        second = (await client.post("/intake/sync/start")).json()
        assert second["started"] is False


class TestDrivenSyncReportsProgress:
    async def test_progress_advances_then_done_with_counts(
        self,
        sync_client: tuple[AsyncClient, SyncProgressStore],
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        client, store = sync_client
        box = _patch_scheduler(
            monkeypatch,
            db_session,
            mail=FakeMail(messages=_mailbox(), cursor="cursor-after"),
            llm=FakeLLM(handler=_routing_handler()),
            web=object(),
        )

        await client.post("/intake/sync/start")
        # Drive the scheduled sync deterministically (no real timing): runs the real
        # SyncMailbox on the test session + FakeMail, advancing the shared store.
        await box["run"]()  # type: ignore[misc, operator]

        progress = (await client.get("/intake/sync/progress")).json()
        assert progress["done"] is True
        assert progress["ok"] is True
        assert progress["running"] is False
        # Two messages routed: one recruitment captured, one invoice discarded.
        assert progress["found"] == 2
        assert progress["processed"] == 2
        assert progress["captured"] == 1
        assert progress["discarded"] == 1
        assert progress["skipped"] == 0

    async def test_captured_recruitment_becomes_conversation(
        self,
        sync_client: tuple[AsyncClient, SyncProgressStore],
        db_session: AsyncSession,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        client, _store = sync_client
        box = _patch_scheduler(
            monkeypatch,
            db_session,
            mail=FakeMail(messages=_mailbox(), cursor="cursor-after"),
            llm=FakeLLM(handler=_routing_handler()),
            web=object(),
        )

        await client.post("/intake/sync/start")
        await box["run"]()  # type: ignore[misc, operator]

        # The invoice was discarded (never stored), so exactly one conversation exists.
        convs = (await client.get("/conversations")).json()
        assert convs["total"] == 1


class TestBlockingPollStillWorks:
    async def test_poll_endpoint_unchanged(
        self,
        sync_client: tuple[AsyncClient, SyncProgressStore],
    ) -> None:
        # Regression guard: the original blocking endpoint still returns the counts
        # inline (it doesn't touch the progress store).
        client, _store = sync_client
        body = (await client.post("/intake/poll")).json()
        assert body["captured"] == 1
        assert body["discarded"] == 1
        assert body["skipped"] == 0
