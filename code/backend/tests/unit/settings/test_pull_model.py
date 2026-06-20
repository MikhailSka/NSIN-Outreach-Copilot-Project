"""Unit tests for the PullModel use-case (SET-2).

PullModel downloads an Ollama model into the running server using the stored
base URL, returning a structured ``PullResult`` instead of raising so the UI can
show success or the failure reason.

Scenarios:
- Success → ok=True, the requested tag echoed, and the catalog records the pull
  against the stored base URL.
- A blank model name → ok=False without calling the catalog.
- A catalog failure (unreachable host / unknown tag) → ok=False with the error,
  never propagated.
"""

import pytest

from features.settings.application.use_cases.pull_model import PullModel
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import FakeModelCatalog, InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class TestPullModelSuccess:
    async def test_ok_true_and_echoes_model(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="qwen2.5",
                ollama_base_url="http://host.docker.internal:11434",
            )
        )
        catalog = FakeModelCatalog()
        result = await PullModel(repo, catalog).execute("qwen2.5:1.5b")
        assert result.ok is True
        assert result.model == "qwen2.5:1.5b"
        assert result.error is None

    async def test_records_pull_against_stored_base_url(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="qwen2.5",
                ollama_base_url="http://host.docker.internal:11434",
            )
        )
        catalog = FakeModelCatalog()
        await PullModel(repo, catalog).execute("llama3.1:8b")
        assert catalog.pulled == [
            ("http://host.docker.internal:11434", "llama3.1:8b")
        ]

    async def test_trims_whitespace(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog()
        result = await PullModel(repo, catalog).execute("  qwen2.5:1.5b  ")
        assert result.model == "qwen2.5:1.5b"
        assert catalog.pulled[0][1] == "qwen2.5:1.5b"


class TestPullModelFailure:
    async def test_blank_model_rejected_without_calling_catalog(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog()
        result = await PullModel(repo, catalog).execute("   ")
        assert result.ok is False
        assert catalog.pulled == []

    async def test_catalog_error_reported_not_ok(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog(error="model not found")
        result = await PullModel(repo, catalog).execute("nope:latest")
        assert result.ok is False
        assert result.error is not None
        assert "model not found" in result.error

    async def test_failure_does_not_raise(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog(error="boom")
        # Must complete without propagating.
        result = await PullModel(repo, catalog).execute("x")
        assert result.ok is False
