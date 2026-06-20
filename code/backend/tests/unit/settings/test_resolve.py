"""Unit tests for ``resolve_llm_provider`` (SET-1).

Resolution is the runtime seam that replaces env-only provider wiring: when the
``app_settings`` row exists, the provider is built from the DB values; when it is
absent, resolution falls back to the env-driven ``build_llm_provider(get_settings())``.
This is what makes the UI provider switch take effect without restarting the app.

Scenarios:
- A stored row → the provider type that matches its ``provider`` value, built
  from the row's model / keys / base_url (asserted via a monkeypatched factory
  spy and via the concrete adapter type).
- No row → the env fallback provider (default ``fake`` → FakeLLM).
"""

import pytest

from features.settings.application.resolve import resolve_llm_provider
from features.settings.domain.models import LLMSettings
from shared.llm.adapters.fake import FakeLLM
from shared.llm.adapters.ollama import OllamaProvider
from shared.llm.port import LLMProvider
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class TestResolveFromStoredRow:
    async def test_row_with_ollama_builds_ollama_provider(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="qwen2.5",
                ollama_base_url="http://host.docker.internal:11434",
            )
        )
        provider = await resolve_llm_provider(repo)
        assert isinstance(provider, OllamaProvider)

    async def test_row_with_fake_builds_fake_provider(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="claude-sonnet-4")
        )
        provider = await resolve_llm_provider(repo)
        assert isinstance(provider, FakeLLM)

    async def test_resolved_provider_satisfies_protocol(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        provider = await resolve_llm_provider(repo)
        assert isinstance(provider, LLMProvider)

    async def test_row_values_are_passed_to_the_factory(self, monkeypatch) -> None:
        """Resolution must build from the ROW's values, not env."""
        captured: dict = {}

        def _spy(provider, model, **kwargs):  # noqa: ANN001, ANN202
            captured["provider"] = provider
            captured["model"] = model
            captured.update(kwargs)
            return FakeLLM()

        monkeypatch.setattr(
            "features.settings.application.resolve.build_provider", _spy
        )
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="gemini",
                model="gemini-1.5-flash",
                gemini_api_key="g-stored",
                ollama_base_url="http://x:11434",
            )
        )
        await resolve_llm_provider(repo)
        assert captured["provider"] == "gemini"
        assert captured["model"] == "gemini-1.5-flash"
        assert captured["gemini_api_key"] == "g-stored"
        assert captured["ollama_base_url"] == "http://x:11434"


class TestResolveFallsBackToEnv:
    async def test_no_row_uses_env_default_fake(self, monkeypatch) -> None:
        # Default env provider is "fake"; ensure no row → FakeLLM.
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        repo = InMemorySettingsRepository(initial=None)
        provider = await resolve_llm_provider(repo)
        assert isinstance(provider, FakeLLM)

    async def test_no_row_delegates_to_build_llm_provider(self, monkeypatch) -> None:
        called: dict = {}

        def _spy(settings):  # noqa: ANN001, ANN202
            called["yes"] = True
            return FakeLLM()

        monkeypatch.setattr(
            "features.settings.application.resolve.build_llm_provider", _spy
        )
        repo = InMemorySettingsRepository(initial=None)
        await resolve_llm_provider(repo)
        assert called.get("yes") is True
