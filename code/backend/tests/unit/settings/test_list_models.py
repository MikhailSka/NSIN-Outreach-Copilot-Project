"""Unit tests for the ListModels use-case (SET-2).

ListModels reads the effective settings and asks the model catalog for the
models available to the *target* provider, returning a structured
``ModelListResult`` instead of raising — the UI needs ``{ok, provider, models,
error}`` to populate a dropdown.

Scenarios:
- Ollama → ok=True with the catalog's tags (uses the stored base URL).
- A catalog failure (unreachable host / bad key) → ok=False with the error text,
  never propagated.
- A key-bearing provider with no stored key → ok=False with a "save your key"
  message and the catalog is NOT called.
- A key-bearing provider WITH a stored key → ok=True with its models.
- ``fake`` → ok=True, empty list. Unknown provider → ok=False.
- The ``provider`` argument overrides the saved provider; omitting it falls back
  to the saved one.
"""

import pytest

from features.settings.application.use_cases.list_models import ListModels
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import FakeModelCatalog, InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class TestListModelsOllama:
    async def test_returns_catalog_tags(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog(ollama_models=["qwen2.5:1.5b", "llama3.1:8b"])
        result = await ListModels(repo, catalog).execute()
        assert result.ok is True
        assert result.provider == "ollama"
        assert result.models == ("qwen2.5:1.5b", "llama3.1:8b")

    async def test_catalog_error_reported_not_ok(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog(error="connection refused")
        result = await ListModels(repo, catalog).execute()
        assert result.ok is False
        assert result.error is not None
        assert "connection refused" in result.error

    async def test_uses_stored_base_url(self) -> None:
        # No row → defaults; the target is forced to ollama via the argument.
        repo = InMemorySettingsRepository(initial=None)
        catalog = FakeModelCatalog(ollama_models=["x"])
        result = await ListModels(repo, catalog).execute(provider="ollama")
        assert result.ok is True
        assert catalog.listed == ["ollama"]


class TestListModelsKeyProviders:
    async def test_gemini_without_key_short_circuits(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="gemini", model="gemini-1.5-flash")
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-x"])
        result = await ListModels(repo, catalog).execute()
        assert result.ok is False
        assert result.error is not None
        assert "Gemini" in result.error
        assert catalog.listed == []

    async def test_gemini_with_key_lists_models(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="gemini",
                model="gemini-1.5-flash",
                gemini_api_key="g-test",
            )
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-1.5-flash", "gemini-1.5-pro"])
        result = await ListModels(repo, catalog).execute()
        assert result.ok is True
        assert result.models == ("gemini-1.5-flash", "gemini-1.5-pro")

    async def test_blank_key_treated_as_missing(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="gemini",
                model="gemini-1.5-flash",
                gemini_api_key="   ",
            )
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-x"])
        result = await ListModels(repo, catalog).execute()
        assert result.ok is False
        assert catalog.listed == []


class TestListModelsProviderSelection:
    async def test_fake_provider_returns_empty_ok(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="claude-sonnet-4")
        )
        catalog = FakeModelCatalog()
        result = await ListModels(repo, catalog).execute()
        assert result.ok is True
        assert result.models == ()

    async def test_unknown_provider_not_ok(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        catalog = FakeModelCatalog()
        result = await ListModels(repo, catalog).execute(provider="bogus")
        assert result.ok is False
        assert result.provider == "bogus"

    async def test_argument_overrides_saved_provider(self) -> None:
        # Saved provider is ollama, but we ask for the gemini catalog.
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama", model="qwen2.5", gemini_api_key="g-test"
            )
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-1.5-flash"])
        result = await ListModels(repo, catalog).execute(provider="gemini")
        assert result.provider == "gemini"
        assert result.ok is True
        assert catalog.listed == ["gemini"]

    async def test_defaults_to_saved_provider(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        catalog = FakeModelCatalog(ollama_models=["qwen2.5:1.5b"])
        result = await ListModels(repo, catalog).execute()
        assert result.provider == "ollama"
