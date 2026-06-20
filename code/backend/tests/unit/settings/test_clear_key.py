"""Unit tests for the ClearApiKey use-case (FR-18 / FR-14).

ClearApiKey nulls the stored cloud key for a provider on the single settings row,
leaving everything else (provider/model, Gmail token + cursor) untouched, and
returns a structured ``ClearKeyResult``. Clearing is idempotent — a keyless
provider, an already-unset key, or no saved row are harmless no-ops.

Scenarios:
- A stored Gemini key → cleared, the key column nulled, provider/model/Gmail kept.
- Anthropic clears independently of Gemini.
- Ollama (keyless) → ok=True no-op, nothing touched.
- Already-unset key / no row → ok=True no-op (cleared=False).
- Unknown provider → ok=False.
"""

import pytest

from features.settings.application.use_cases.clear_key import ClearApiKey
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class TestClearGeminiKey:
    async def test_clears_stored_gemini_key(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="gemini", model="gemini-1.5-flash", gemini_api_key="g-secret")
        )
        result = await ClearApiKey(repo).execute("gemini")
        assert result.ok is True
        assert result.cleared is True
        stored = await repo.get()
        assert stored is not None
        assert stored.gemini_api_key is None

    async def test_leaves_provider_model_and_gmail_untouched(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="gemini",
                model="gemini-1.5-flash",
                gemini_api_key="g-secret",
                gmail_token='{"token": "t"}',
                gmail_poll_cursor="123",
            )
        )
        await ClearApiKey(repo).execute("gemini")
        stored = await repo.get()
        assert stored is not None
        assert stored.provider == "gemini"
        assert stored.model == "gemini-1.5-flash"
        # Distinct from Gmail disconnect: the token and cursor survive.
        assert stored.gmail_token == '{"token": "t"}'
        assert stored.gmail_poll_cursor == "123"

    async def test_provider_is_case_insensitive(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="gemini", gemini_api_key="g-secret")
        )
        result = await ClearApiKey(repo).execute("GEMINI")
        assert result.cleared is True
        stored = await repo.get()
        assert stored is not None
        assert stored.gemini_api_key is None


class TestClearAnthropicKey:
    async def test_clears_anthropic_independently_of_gemini(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                anthropic_api_key="sk-anthropic",
                gemini_api_key="g-secret",
            )
        )
        await ClearApiKey(repo).execute("anthropic")
        stored = await repo.get()
        assert stored is not None
        assert stored.anthropic_api_key is None
        # The Gemini key is untouched.
        assert stored.gemini_api_key == "g-secret"


class TestClearKeyNoOps:
    async def test_ollama_is_keyless_noop(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", gemini_api_key="g-secret")
        )
        result = await ClearApiKey(repo).execute("ollama")
        assert result.ok is True
        assert result.cleared is False
        # A keyless provider never touches a stored key.
        stored = await repo.get()
        assert stored is not None
        assert stored.gemini_api_key == "g-secret"

    async def test_already_unset_key_is_noop(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="gemini", gemini_api_key=None)
        )
        result = await ClearApiKey(repo).execute("gemini")
        assert result.ok is True
        assert result.cleared is False

    async def test_no_row_is_noop(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        result = await ClearApiKey(repo).execute("gemini")
        assert result.ok is True
        assert result.cleared is False
        assert await repo.get() is None


class TestClearKeyUnknownProvider:
    async def test_unknown_provider_reports_not_ok(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="gemini", gemini_api_key="g-secret")
        )
        result = await ClearApiKey(repo).execute("openai")
        assert result.ok is False
        assert result.error is not None
        # Nothing was cleared.
        stored = await repo.get()
        assert stored is not None
        assert stored.gemini_api_key == "g-secret"
