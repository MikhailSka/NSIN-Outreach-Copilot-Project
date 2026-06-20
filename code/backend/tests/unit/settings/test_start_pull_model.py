"""Unit tests for the StartPullModel use-case (SET-2 / FR-14 background pull).

StartPullModel replaces the old blocking pull: it kicks the download off on a
background task and returns immediately ("started"), streaming progress into the
``PullProgressStore`` for the poll endpoint to read.

To keep the tests deterministic the background driver ``_run`` is awaited
directly (rather than through ``asyncio.create_task``), so the assertions observe
the store's terminal state without racing the event loop.

Scenarios:
- ``execute`` resolves the stored base URL, begins progress, and returns
  ok=True (started).
- A blank model name → ok=False without starting a pull.
- ``_run`` over a scripted success stream → the store ends ``done=True, ok=True``
  and reflects the last progress event.
- ``_run`` over a stream whose event carries ``error`` → ``done=True, ok=False``
  with the error.
- ``_run`` when the catalog raises mid-stream → ``done=True, ok=False`` with the
  reason (never propagates).
"""

import pytest

from features.settings.application.pull_progress import PullProgressStore
from features.settings.application.use_cases.start_pull_model import StartPullModel
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import FakeModelCatalog, InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


def _repo(base_url: str = "http://host.docker.internal:11434") -> InMemorySettingsRepository:
    return InMemorySettingsRepository(
        LLMSettings(provider="ollama", model="qwen2.5", ollama_base_url=base_url)
    )


class TestStartPullModelStart:
    async def test_returns_started_and_begins_progress(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog()
        result = await StartPullModel(_repo(), catalog, store).execute("qwen2.5:1.5b")
        assert result.ok is True
        assert result.model == "qwen2.5:1.5b"
        assert result.error is None
        # A row exists immediately (not yet done — the task runs in the background).
        progress = store.get("qwen2.5:1.5b")
        assert progress.model == "qwen2.5:1.5b"

    async def test_trims_whitespace(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog()
        result = await StartPullModel(_repo(), catalog, store).execute(
            "  qwen2.5:1.5b  "
        )
        assert result.model == "qwen2.5:1.5b"

    async def test_blank_model_rejected_without_starting(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog()
        result = await StartPullModel(_repo(), catalog, store).execute("   ")
        assert result.ok is False
        # Nothing was registered or streamed.
        assert catalog.streamed == []
        assert store.get("").done is False


class TestStartPullModelRun:
    async def test_success_stream_finishes_ok(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog(
            pull_events=[
                {"status": "pulling manifest"},
                {"status": "downloading", "completed": 500, "total": 1000},
                {"status": "downloading", "completed": 1000, "total": 1000},
                {"status": "success"},
            ]
        )
        use_case = StartPullModel(_repo(), catalog, store)
        store.begin("qwen2.5:1.5b")
        # Drive the background loop directly for determinism.
        await use_case._run("http://host.docker.internal:11434", "qwen2.5:1.5b")

        progress = store.get("qwen2.5:1.5b")
        assert progress.done is True
        assert progress.ok is True
        assert progress.error is None
        # Reflects the final 'success' event the loop ended on.
        assert progress.status == "success"
        # The stream was driven against the stored base URL.
        assert catalog.streamed == [
            ("http://host.docker.internal:11434", "qwen2.5:1.5b")
        ]

    async def test_progress_is_recorded_from_events(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog(
            pull_events=[
                {"status": "downloading", "completed": 250, "total": 1000},
            ]
        )
        use_case = StartPullModel(_repo(), catalog, store)
        store.begin("llama3.1:8b")
        await use_case._run("http://host.docker.internal:11434", "llama3.1:8b")

        progress = store.get("llama3.1:8b")
        # Last seen byte counts survive into the finished snapshot.
        assert progress.completed == 250
        assert progress.total == 1000
        assert progress.done is True
        assert progress.ok is True

    async def test_error_event_finishes_not_ok(self) -> None:
        store = PullProgressStore()
        catalog = FakeModelCatalog(
            pull_events=[
                {"status": "pulling manifest"},
                {"error": "pull model manifest: file does not exist"},
            ]
        )
        use_case = StartPullModel(_repo(), catalog, store)
        store.begin("nope:latest")
        await use_case._run("http://host.docker.internal:11434", "nope:latest")

        progress = store.get("nope:latest")
        assert progress.done is True
        assert progress.ok is False
        assert progress.error is not None
        assert "file does not exist" in progress.error

    async def test_catalog_exception_finishes_not_ok(self) -> None:
        store = PullProgressStore()
        # ``error`` makes the fake raise as soon as the stream is consumed.
        catalog = FakeModelCatalog(error="All connection attempts failed")
        use_case = StartPullModel(_repo(), catalog, store)
        store.begin("qwen2.5")
        # Must complete without propagating.
        await use_case._run("http://host.docker.internal:11434", "qwen2.5")

        progress = store.get("qwen2.5")
        assert progress.done is True
        assert progress.ok is False
        assert progress.error is not None
        assert "connection attempts failed" in progress.error
