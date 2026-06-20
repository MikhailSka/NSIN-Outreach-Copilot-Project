"""Unit tests for per-AI-action resolution (FR-14 / ADR-015).

``resolve_provider_for_action`` generalises the single-provider seam: each canonical
action (``filter`` / ``extract`` / ``research`` / ``draft`` / ``ai_edit``) resolves its
OWN ``{provider, model}`` from the ``llm_action_config`` map, falling back to the global
default (the row's ``provider`` / ``model``) for every key it does not set. ``filter``
additionally defaults its model to ``TRIAGE_MODEL`` (ADR-014) when no override pins one.
``resolve_prompt_for_action`` returns the per-action prompt-override template, or None.

These run against the in-memory ``InMemorySettingsRepository`` with a monkeypatched
``build_provider`` spy so the exact ``(provider, model)`` handed to the factory can be
asserted without a live model.
"""

import pytest

from features.settings.application.resolve import (
    resolve_llm_provider,
    resolve_prompt_for_action,
    resolve_provider_for_action,
    resolve_triage_provider,
)
from features.settings.domain.models import LLMSettings
from shared.llm.adapters.fake import FakeLLM
from shared.llm.port import LLMProvider
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


def _spy(monkeypatch) -> dict:  # noqa: ANN001
    """Patch ``build_provider`` on the resolve module with a capturing spy.

    Returns the dict the spy writes ``provider`` / ``model`` / kwargs into, so a test
    asserts exactly what resolution would build.
    """
    captured: dict = {}

    def _fake(provider, model, **kwargs):  # noqa: ANN001, ANN202
        captured["provider"] = provider
        captured["model"] = model
        captured.update(kwargs)
        return FakeLLM()

    monkeypatch.setattr(
        "features.settings.application.resolve.build_provider", _fake
    )
    return captured


class TestActionModelOverride:
    async def test_action_with_model_override_uses_it(self, monkeypatch) -> None:
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="global-model",
                action_config={"draft": {"model": "draft-model"}},
            )
        )
        await resolve_provider_for_action(repo, "draft")
        # Provider inherits the global default; the model is the per-action override.
        assert captured["provider"] == "ollama"
        assert captured["model"] == "draft-model"

    async def test_action_without_entry_falls_back_to_global_default(
        self, monkeypatch
    ) -> None:
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="global-model",
                action_config={"draft": {"model": "draft-model"}},
            )
        )
        # ``research`` has no entry → both provider and model are the global default.
        await resolve_provider_for_action(repo, "research")
        assert captured["provider"] == "ollama"
        assert captured["model"] == "global-model"

    async def test_full_provider_and_model_override_switches_both(
        self, monkeypatch
    ) -> None:
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="global-model",
                gemini_api_key="g-key",
                action_config={
                    "research": {"provider": "gemini", "model": "gemini-1.5-pro"}
                },
            )
        )
        await resolve_provider_for_action(repo, "research")
        assert captured["provider"] == "gemini"
        assert captured["model"] == "gemini-1.5-pro"
        # Keys always come from the row, never a per-action override.
        assert captured["gemini_api_key"] == "g-key"


class TestFilterTriageModelDefault:
    async def test_filter_default_respects_triage_model_env(self, monkeypatch) -> None:
        monkeypatch.setenv("TRIAGE_MODEL", "cheap-triage")
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="global-model")
        )
        # No explicit ``filter`` override → its DEFAULT model is TRIAGE_MODEL.
        await resolve_provider_for_action(repo, "filter")
        assert captured["model"] == "cheap-triage"

    async def test_filter_explicit_override_beats_triage_model_env(
        self, monkeypatch
    ) -> None:
        monkeypatch.setenv("TRIAGE_MODEL", "cheap-triage")
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="global-model",
                action_config={"filter": {"model": "pinned-filter"}},
            )
        )
        # An explicit per-action model wins over the TRIAGE_MODEL default.
        await resolve_provider_for_action(repo, "filter")
        assert captured["model"] == "pinned-filter"

    async def test_non_filter_action_ignores_triage_model_env(
        self, monkeypatch
    ) -> None:
        monkeypatch.setenv("TRIAGE_MODEL", "cheap-triage")
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="global-model")
        )
        # TRIAGE_MODEL only biases ``filter``; ``extract`` keeps the global model.
        await resolve_provider_for_action(repo, "extract")
        assert captured["model"] == "global-model"


class TestBackwardCompatWrappers:
    async def test_resolve_llm_provider_equals_extract_default(
        self, monkeypatch
    ) -> None:
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="global-model")
        )
        await resolve_llm_provider(repo)
        # The global-default wrapper builds the row's provider/model unchanged.
        assert captured["provider"] == "ollama"
        assert captured["model"] == "global-model"

    async def test_resolve_triage_provider_equals_filter(self, monkeypatch) -> None:
        monkeypatch.setenv("TRIAGE_MODEL", "cheap-triage")
        captured = _spy(monkeypatch)
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="global-model")
        )
        await resolve_triage_provider(repo)
        assert captured["model"] == "cheap-triage"

    async def test_no_row_falls_back_to_env_provider(self, monkeypatch) -> None:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        repo = InMemorySettingsRepository(initial=None)
        # No row → env-driven default (``fake`` → FakeLLM), for any action.
        provider = await resolve_provider_for_action(repo, "draft")
        assert isinstance(provider, FakeLLM)
        assert isinstance(provider, LLMProvider)


class TestResolvePromptForAction:
    async def test_returns_stored_prompt_override(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"prompt": "Write it like {profile}."}},
            )
        )
        assert await resolve_prompt_for_action(repo, "draft") == "Write it like {profile}."

    async def test_no_entry_returns_none(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="m", action_config={})
        )
        assert await resolve_prompt_for_action(repo, "draft") is None

    async def test_blank_prompt_returns_none(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"prompt": "   "}},
            )
        )
        assert await resolve_prompt_for_action(repo, "draft") is None

    async def test_no_row_returns_none(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        assert await resolve_prompt_for_action(repo, "draft") is None
