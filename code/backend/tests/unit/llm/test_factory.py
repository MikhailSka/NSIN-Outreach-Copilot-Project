"""Unit tests for shared.llm.factory (FR-14 / ADR-001).

Tests cover build_llm_provider dispatching to:
- FakeLLM for provider="fake"
- OllamaProvider for provider="ollama" (no API key needed)
- GeminiProvider for provider="gemini" with key env var present
- ConfigurationError (message names the env var) for provider="gemini"
  when the key env var is absent
- ConfigurationError (listing supported providers) for unknown provider

They also cover ``build_provider`` (SET-1), the explicit-argument sibling that
runtime settings use: it dispatches on a bare provider name + model + keys
(passed in, not read from env) so the UI-configured provider can be built without
a Settings object.

Each returned object must satisfy the LLMProvider Protocol.
All tests are fully offline — no network I/O.
"""

import pytest

from app.settings import Settings
from shared.errors import ConfigurationError
from shared.llm.adapters.fake import FakeLLM
from shared.llm.adapters.gemini import GeminiProvider
from shared.llm.adapters.ollama import OllamaProvider
from shared.llm.factory import build_llm_provider, build_provider
from shared.llm.port import LLMProvider

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _settings(**overrides) -> Settings:
    """Build a Settings instance with test-safe defaults, applying overrides."""
    defaults = {
        "llm_provider": "fake",
        "llm_model": "test-model",
        "llm_api_key_ref": "GEMINI_API_KEY",
        "ollama_base_url": "http://localhost:11434",
        "database_url": "postgresql+asyncpg://outreach:outreach@db:5432/outreach",
    }
    defaults.update(overrides)
    return Settings(**defaults)


# ---------------------------------------------------------------------------
# Provider: fake
# ---------------------------------------------------------------------------


class TestBuildFakeProvider:
    def test_returns_fake_llm_instance(self, monkeypatch) -> None:
        settings = _settings(llm_provider="fake")
        provider = build_llm_provider(settings)
        assert isinstance(provider, FakeLLM)

    def test_fake_satisfies_llm_provider_protocol(self, monkeypatch) -> None:
        settings = _settings(llm_provider="fake")
        provider = build_llm_provider(settings)
        assert isinstance(provider, LLMProvider)

    def test_no_api_key_required_for_fake(self, monkeypatch) -> None:
        """Building fake provider must not read any env var."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        settings = _settings(llm_provider="fake")
        # Should not raise even with no env vars set
        provider = build_llm_provider(settings)
        assert isinstance(provider, FakeLLM)


# ---------------------------------------------------------------------------
# Provider: ollama
# ---------------------------------------------------------------------------


class TestBuildOllamaProvider:
    def test_returns_ollama_provider_instance(self, monkeypatch) -> None:
        settings = _settings(
            llm_provider="ollama",
            llm_model="llama3",
            ollama_base_url="http://localhost:11434",
        )
        provider = build_llm_provider(settings)
        assert isinstance(provider, OllamaProvider)

    def test_ollama_satisfies_llm_provider_protocol(self, monkeypatch) -> None:
        settings = _settings(
            llm_provider="ollama",
            llm_model="llama3",
            ollama_base_url="http://localhost:11434",
        )
        provider = build_llm_provider(settings)
        assert isinstance(provider, LLMProvider)

    def test_no_api_key_required_for_ollama(self, monkeypatch) -> None:
        """Ollama must build successfully with no API key env vars set."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        settings = _settings(llm_provider="ollama")
        provider = build_llm_provider(settings)
        assert isinstance(provider, OllamaProvider)


# ---------------------------------------------------------------------------
# Provider: gemini
# ---------------------------------------------------------------------------


class TestBuildGeminiProvider:
    def test_returns_gemini_provider_when_key_set(self, monkeypatch) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
        settings = _settings(
            llm_provider="gemini",
            llm_api_key_ref="GEMINI_API_KEY",
            llm_model="gemini-1.5-flash",
        )
        provider = build_llm_provider(settings)
        assert isinstance(provider, GeminiProvider)

    def test_gemini_satisfies_llm_provider_protocol(self, monkeypatch) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
        settings = _settings(
            llm_provider="gemini",
            llm_api_key_ref="GEMINI_API_KEY",
            llm_model="gemini-1.5-flash",
        )
        provider = build_llm_provider(settings)
        assert isinstance(provider, LLMProvider)

    def test_raises_configuration_error_when_gemini_key_missing(self, monkeypatch) -> None:
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        settings = _settings(
            llm_provider="gemini",
            llm_api_key_ref="GEMINI_API_KEY",
        )
        with pytest.raises(ConfigurationError):
            build_llm_provider(settings)

    def test_error_message_names_gemini_env_var(self, monkeypatch) -> None:
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        settings = _settings(
            llm_provider="gemini",
            llm_api_key_ref="GEMINI_API_KEY",
        )
        with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
            build_llm_provider(settings)

    def test_raises_when_gemini_key_is_empty(self, monkeypatch) -> None:
        monkeypatch.setenv("GEMINI_API_KEY", "")
        settings = _settings(llm_provider="gemini", llm_api_key_ref="GEMINI_API_KEY")
        with pytest.raises(ConfigurationError):
            build_llm_provider(settings)


# ---------------------------------------------------------------------------
# Unknown provider
# ---------------------------------------------------------------------------


class TestBuildUnknownProvider:
    def test_raises_configuration_error_for_unknown_provider(self, monkeypatch) -> None:
        settings = _settings(llm_provider="gpt4all")
        with pytest.raises(ConfigurationError):
            build_llm_provider(settings)

    def test_error_message_names_the_unknown_provider(self, monkeypatch) -> None:
        settings = _settings(llm_provider="gpt4all")
        with pytest.raises(ConfigurationError, match="gpt4all"):
            build_llm_provider(settings)

    def test_error_message_lists_supported_providers(self, monkeypatch) -> None:
        """The error must enumerate the supported provider names."""
        settings = _settings(llm_provider="mystery_model")
        with pytest.raises(ConfigurationError, match="fake"):
            build_llm_provider(settings)

    def test_error_includes_ollama_in_supported_list(self, monkeypatch) -> None:
        settings = _settings(llm_provider="mystery_model")
        with pytest.raises(ConfigurationError, match="ollama"):
            build_llm_provider(settings)

    def test_error_includes_gemini_in_supported_list(self, monkeypatch) -> None:
        settings = _settings(llm_provider="mystery_model")
        with pytest.raises(ConfigurationError, match="gemini"):
            build_llm_provider(settings)

    def test_empty_string_provider_raises_configuration_error(self, monkeypatch) -> None:
        settings = _settings(llm_provider="")
        with pytest.raises(ConfigurationError):
            build_llm_provider(settings)


# ---------------------------------------------------------------------------
# build_provider — explicit-argument sibling used by runtime settings (SET-1)
# ---------------------------------------------------------------------------


class TestBuildProviderFromArgs:
    def test_fake_returns_fake_llm(self) -> None:
        provider = build_provider("fake", "any-model")
        assert isinstance(provider, FakeLLM)

    def test_ollama_built_from_base_url(self) -> None:
        provider = build_provider(
            "ollama", "qwen2.5", ollama_base_url="http://x:11434"
        )
        assert isinstance(provider, OllamaProvider)

    def test_gemini_built_from_explicit_key(self) -> None:
        provider = build_provider(
            "gemini", "gemini-1.5-flash", gemini_api_key="g-test"
        )
        assert isinstance(provider, GeminiProvider)

    def test_built_provider_satisfies_protocol(self) -> None:
        provider = build_provider("ollama", "qwen2.5", ollama_base_url="http://x")
        assert isinstance(provider, LLMProvider)

    def test_gemini_missing_key_raises_configuration_error(self) -> None:
        with pytest.raises(ConfigurationError):
            build_provider("gemini", "gemini-1.5-flash", gemini_api_key=None)

    def test_unknown_provider_raises_configuration_error(self) -> None:
        with pytest.raises(ConfigurationError, match="gpt4all"):
            build_provider("gpt4all", "x")

    def test_unknown_provider_lists_supported(self) -> None:
        with pytest.raises(ConfigurationError, match="gemini"):
            build_provider("mystery", "x")

    def test_ollama_defaults_base_url_when_omitted(self) -> None:
        # No base_url passed: must still build (uses a sane default), not crash.
        provider = build_provider("ollama", "qwen2.5")
        assert isinstance(provider, OllamaProvider)
