"""Unit tests for the ADR-006 background pipeline runner (``orchestrator.background``).

``schedule_pipeline`` creates an ``asyncio.Task`` for ``_run`` and RETURNS it (the test
seam — a caller can ``await`` the returned task) while keeping a strong reference so the
loop never GCs an in-flight task. ``_run`` opens its OWN fresh session, runs the
orchestrator, and persists the final status: ``"ready"`` on success, ``"failed"`` on an
infrastructure-level crash (the pipeline itself degrades gracefully, NFR-04).

These tests isolate that control flow WITHOUT a database or network: the composition
factories and the sessionmaker the runner imports are monkeypatched, so the assertions
are about which status the runner persists, not about real DB rows. (The end-to-end
"messages → analyzing → ready" path is covered by the integration suite.)
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

import orchestrator.background as background

pytestmark = pytest.mark.asyncio


class _FakeSession:
    """Async-context-manager session double recording commit/rollback."""

    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True


class _FakeConversationRepo:
    """Records the status the runner sets, per session instance."""

    def __init__(self, sink: list[str]) -> None:
        self._sink = sink

    async def set_analysis_status(self, conversation_id: object, status: str) -> bool:
        self._sink.append(status)
        return True


class _FakeOrchestrator:
    """``run`` either records the call or raises a forced infra-level error."""

    def __init__(self, *, raises: bool) -> None:
        self._raises = raises
        self.ran = False

    async def run(self, *, conversation_id: object) -> object:
        if self._raises:
            raise RuntimeError("forced session/provider failure")
        self.ran = True
        return SimpleNamespace(conversation_id=conversation_id)


def _install(
    monkeypatch: pytest.MonkeyPatch, *, orchestrator_raises: bool
) -> dict[str, object]:
    """Patch the runner's composition + sessionmaker seams with in-memory doubles.

    Returns a box exposing the recorded statuses and the sessions created, so a test
    can assert the runner persisted "ready" / "failed" and committed.
    """
    statuses: list[str] = []
    sessions: list[_FakeSession] = []

    def _fake_sessionmaker():  # noqa: ANN202 - returns a callable making sessions
        def _make() -> _FakeSession:
            session = _FakeSession()
            sessions.append(session)
            return session

        return _make

    monkeypatch.setattr(background, "get_sessionmaker", _fake_sessionmaker)

    import app.composition as composition

    async def _fake_resolve(_session: object) -> object:
        return SimpleNamespace(name="fake-provider")

    async def _fake_optional_override(
        _session: object, _provider: object, _model: object
    ) -> object:
        # No ad-hoc dropdown override in these control-flow tests → the pass runs on the
        # resolved default (matches the FR-14 "both-present" guard returning None).
        return None

    async def _fake_make_orch(
        _session: object, _llm: object, _web: object, *, override: object = None
    ) -> object:
        return _FakeOrchestrator(raises=orchestrator_raises)

    monkeypatch.setattr(composition, "resolve_llm_provider_from_session", _fake_resolve)
    monkeypatch.setattr(composition, "resolve_optional_override", _fake_optional_override)
    monkeypatch.setattr(composition, "get_web_research", lambda: SimpleNamespace())
    monkeypatch.setattr(composition, "make_pipeline_orchestrator", _fake_make_orch)
    monkeypatch.setattr(
        composition,
        "make_conversation_repository",
        lambda _session: _FakeConversationRepo(statuses),
    )

    return {"statuses": statuses, "sessions": sessions}


class TestRunSuccess:
    async def test_sets_ready_and_commits(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        box = _install(monkeypatch, orchestrator_raises=False)

        await background._run(uuid4())

        assert box["statuses"] == [background.STATUS_READY]
        # The single success session committed; nothing rolled back.
        sessions = box["sessions"]
        assert len(sessions) == 1
        assert sessions[0].committed is True


class TestRunFailure:
    async def test_sets_failed_on_orchestrator_crash(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        box = _install(monkeypatch, orchestrator_raises=True)

        # _run never propagates — it records "failed" best-effort instead.
        await background._run(uuid4())

        assert box["statuses"] == [background.STATUS_FAILED]
        # Two sessions opened: the failed run, then the fresh failure-marking session
        # (which commits the "failed" write).
        sessions = box["sessions"]
        assert len(sessions) == 2
        assert sessions[1].committed is True


class TestScheduleReturnsAwaitableTask:
    async def test_schedule_returns_task_and_tracks_then_discards(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        box = _install(monkeypatch, orchestrator_raises=False)

        task = background.schedule_pipeline(uuid4())
        # The task is tracked while running (strong ref so it isn't GC'd)...
        assert task in background._tasks

        await task

        # ...and discarded once done, so the set does not leak.
        assert task not in background._tasks
        assert box["statuses"] == [background.STATUS_READY]
