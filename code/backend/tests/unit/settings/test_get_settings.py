"""Unit tests for the GetSettings use-case (SET-1).

GetSettings returns the effective LLM settings the rest of the app would use:
the stored row when present, otherwise the env defaults (so the GET endpoint can
show meaningful values before anything is saved). It returns the raw domain
``LLMSettings`` (keys included); MASKING happens at the HTTP boundary, not here.

Scenarios:
- A stored row is returned as-is.
- No row → env-derived defaults (provider/model/base_url from Settings).
"""

import pytest

from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class TestGetSettingsStoredRow:
    async def test_returns_stored_row(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        result = await GetSettings(settings=repo).execute()
        assert result.provider == "ollama"
        assert result.model == "qwen2.5"

    async def test_returns_stored_keys(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="claude_code",
                model="claude-sonnet-4",
                anthropic_api_key="sk-stored",
            )
        )
        result = await GetSettings(settings=repo).execute()
        assert result.anthropic_api_key == "sk-stored"


class TestGetSettingsEnvFallback:
    async def test_no_row_returns_env_defaults(self, monkeypatch) -> None:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        repo = InMemorySettingsRepository(initial=None)
        result = await GetSettings(settings=repo).execute()
        # Default env provider is "fake".
        assert result.provider == "fake"

    async def test_no_row_has_a_model(self, monkeypatch) -> None:
        repo = InMemorySettingsRepository(initial=None)
        result = await GetSettings(settings=repo).execute()
        assert result.model  # non-empty default from Settings

    async def test_no_row_has_ollama_base_url(self, monkeypatch) -> None:
        repo = InMemorySettingsRepository(initial=None)
        result = await GetSettings(settings=repo).execute()
        assert result.ollama_base_url
