"""Unit tests for the StartOllama use-case (SET-2).

StartOllama boots the bundled Ollama container via the engine port, waits until
it answers (probed through the model catalog), and reports a structured
``StartResult`` instead of raising. It reads the persisted ``ollama_device``
setting (default GPU when no row exists) and passes it to the engine as
``use_gpu`` so the engine starts on the user's chosen device (SET-2).

Scenarios:
- Success → ok=True with the engine's base URL; the engine was asked to start.
- Engine failure (Docker unreachable / pull failed) → ok=False with the error,
  never propagated, and no readiness wait.
- Device selection → the persisted ``ollama_device`` flows through as ``use_gpu``
  (gpu/no-row → True, cpu → False).
"""

import pytest

from features.settings.application.use_cases.start_ollama import StartOllama
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import (
    FakeModelCatalog,
    FakeOllamaEngine,
    InMemorySettingsRepository,
)

pytestmark = pytest.mark.asyncio


def _make_uc(
    engine: FakeOllamaEngine,
    catalog: FakeModelCatalog,
    repo: InMemorySettingsRepository | None = None,
) -> StartOllama:
    return StartOllama(engine, catalog, repo or InMemorySettingsRepository())


class TestStartOllamaSuccess:
    async def test_ok_with_base_url(self) -> None:
        engine = FakeOllamaEngine(base_url="http://ollama:11434")
        # Catalog answers immediately → readiness probe passes on the first try.
        catalog = FakeModelCatalog(ollama_models=[])
        result = await _make_uc(engine, catalog).execute()
        assert result.ok is True
        assert result.base_url == "http://ollama:11434"
        assert result.error is None

    async def test_requests_engine_start(self) -> None:
        engine = FakeOllamaEngine()
        catalog = FakeModelCatalog(ollama_models=["qwen2.5:1.5b"])
        await _make_uc(engine, catalog).execute()
        assert engine.started == 1


class TestStartOllamaFailure:
    async def test_engine_error_reported_not_ok(self) -> None:
        engine = FakeOllamaEngine(error="Could not reach Docker")
        catalog = FakeModelCatalog()
        result = await _make_uc(engine, catalog).execute()
        assert result.ok is False
        assert result.error is not None
        assert "Docker" in result.error

    async def test_failure_does_not_raise(self) -> None:
        engine = FakeOllamaEngine(error="boom")
        catalog = FakeModelCatalog()
        result = await _make_uc(engine, catalog).execute()
        assert result.ok is False
        assert result.base_url is None


class TestStartOllamaDeviceSelection:
    """SET-2: the persisted ollama_device drives the engine's ``use_gpu``."""

    async def test_no_row_defaults_to_gpu(self) -> None:
        engine = FakeOllamaEngine()
        catalog = FakeModelCatalog(ollama_models=[])
        # Empty repo → default GPU LLMSettings → use_gpu True.
        await _make_uc(engine, catalog, InMemorySettingsRepository()).execute()
        assert engine.started_with_gpu is True

    async def test_gpu_setting_starts_on_gpu(self) -> None:
        engine = FakeOllamaEngine()
        catalog = FakeModelCatalog(ollama_models=[])
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5", ollama_device="gpu")
        )
        await _make_uc(engine, catalog, repo).execute()
        assert engine.started_with_gpu is True

    async def test_cpu_setting_starts_on_cpu(self) -> None:
        engine = FakeOllamaEngine()
        catalog = FakeModelCatalog(ollama_models=[])
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5", ollama_device="cpu")
        )
        await _make_uc(engine, catalog, repo).execute()
        assert engine.started_with_gpu is False
