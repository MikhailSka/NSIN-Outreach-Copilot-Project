"""Unit tests for the TestConnection use-case (SET-1).

TestConnection probes the CURRENTLY-resolved provider with a tiny prompt and
reports a structured result instead of raising — the UI needs ``{ok, provider,
model, error}`` to show a red/green status. A working provider (e.g. the fake)
returns ``ok=True``; a provider whose ``generate`` raises is caught and reported
as ``ok=False`` with the error text. It must NEVER propagate the exception.

Scenarios:
- Fake provider → ok=True, no error, provider/model echoed from the settings.
- A provider whose ``generate`` raises → ok=False with the error message.
- No stored row → falls back to env (default fake) → ok=True.
"""

import pytest

from features.settings.application.use_cases.test_connection import TestConnection
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


class _BoomLLM:
    """An LLMProvider whose generate always raises (simulates a bad key / host)."""

    async def generate(self, prompt, *, system=None, temperature=0.2, max_tokens=None):  # noqa: ANN001, ANN201
        raise RuntimeError("connection refused")


class TestConnectionOk:
    async def test_fake_provider_reports_ok(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="claude-sonnet-4")
        )
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.ok is True

    async def test_ok_result_has_no_error(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="claude-sonnet-4")
        )
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.error is None

    async def test_result_echoes_provider_and_model(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="my-model")
        )
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.provider == "fake"
        assert result.model == "my-model"

    async def test_no_row_falls_back_to_env_fake_ok(self, monkeypatch) -> None:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        repo = InMemorySettingsRepository(initial=None)
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.ok is True


class TestConnectionFailure:
    async def test_provider_error_reported_as_not_ok(self, monkeypatch) -> None:
        # Force the resolver inside the use-case to hand back a failing provider.
        async def _resolve(_repo):  # noqa: ANN001, ANN202
            return _BoomLLM()

        monkeypatch.setattr(
            "features.settings.application.use_cases.test_connection.resolve_llm_provider",
            _resolve,
        )
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.ok is False

    async def test_failure_result_carries_error_text(self, monkeypatch) -> None:
        async def _resolve(_repo):  # noqa: ANN001, ANN202
            return _BoomLLM()

        monkeypatch.setattr(
            "features.settings.application.use_cases.test_connection.resolve_llm_provider",
            _resolve,
        )
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        uc = TestConnection(settings=repo)
        result = await uc.execute()
        assert result.error is not None
        assert "connection refused" in result.error

    async def test_failure_does_not_raise(self, monkeypatch) -> None:
        async def _resolve(_repo):  # noqa: ANN001, ANN202
            return _BoomLLM()

        monkeypatch.setattr(
            "features.settings.application.use_cases.test_connection.resolve_llm_provider",
            _resolve,
        )
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        uc = TestConnection(settings=repo)
        # Must complete without propagating.
        result = await uc.execute()
        assert result.provider == "ollama"
