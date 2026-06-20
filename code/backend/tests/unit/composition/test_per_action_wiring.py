"""Regression tests for the composition-root per-action wiring (FR-14).

``_action_provider_and_prompt`` is the seam every AI ``make_*`` factory uses to decide,
per action: which provider answers (the injected global default vs a distinct
per-action one) and which prompt template to apply. The invariants that protect the rest
of the suite + the €0 default:

- **Empty config** → the action keeps the EXACT provider the endpoint injected (the
  scripted ``FakeLLM`` in tests) and no prompt override. This is what makes an empty
  ``llm_action_config`` reproduce today's single-provider wiring (and keeps the
  sequential-FakeLLM pipeline tests green).
- **A prompt-only override** → still the injected default provider (a prompt override
  never changes which model answers), plus the resolved template.
- **A provider/model override** → a DISTINCT provider built from the row, NOT the
  injected default.
- **An ad-hoc per-run override** (the action's model dropdown) → that exact provider,
  winning over BOTH the per-action config and the default, while still applying the
  action's configured prompt template.

These monkeypatch ``make_settings_repository`` so the helper reads an in-memory row with
no database.
"""

import pytest

import app.composition as comp
from features.settings.domain.models import LLMSettings
from shared.llm.adapters.fake import FakeLLM
from shared.llm.adapters.ollama import OllamaProvider
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


def _patch_repo(monkeypatch, settings: LLMSettings | None) -> None:  # noqa: ANN001
    repo = InMemorySettingsRepository(settings)
    monkeypatch.setattr(comp, "make_settings_repository", lambda _session: repo)


class TestActionProviderAndPrompt:
    async def test_empty_config_returns_injected_default(self, monkeypatch) -> None:
        _patch_repo(monkeypatch, LLMSettings(provider="ollama", model="m"))
        default = FakeLLM()
        provider, prompt = await comp._action_provider_and_prompt(
            object(), "extract", default
        )
        # No per-action override → the SAME injected default instance, no prompt.
        assert provider is default
        assert prompt is None

    async def test_no_row_returns_injected_default(self, monkeypatch) -> None:
        _patch_repo(monkeypatch, None)
        default = FakeLLM()
        provider, prompt = await comp._action_provider_and_prompt(
            object(), "draft", default
        )
        assert provider is default
        assert prompt is None

    async def test_prompt_only_override_keeps_default_provider(
        self, monkeypatch
    ) -> None:
        _patch_repo(
            monkeypatch,
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"prompt": "Write it: {profile}"}},
            ),
        )
        default = FakeLLM()
        provider, prompt = await comp._action_provider_and_prompt(
            object(), "draft", default
        )
        # A prompt-only override does NOT switch the provider …
        assert provider is default
        # … but the template is resolved and returned.
        assert prompt == "Write it: {profile}"

    async def test_provider_override_builds_distinct_provider(
        self, monkeypatch
    ) -> None:
        _patch_repo(
            monkeypatch,
            LLMSettings(
                provider="fake",
                model="global",
                ollama_base_url="http://x:11434",
                action_config={"draft": {"provider": "ollama", "model": "qwen2.5"}},
            ),
        )
        default = FakeLLM()
        provider, _ = await comp._action_provider_and_prompt(
            object(), "draft", default
        )
        # The action pinned ollama → a real OllamaProvider, NOT the injected default.
        assert provider is not default
        assert isinstance(provider, OllamaProvider)


class TestAdHocOverrideWins:
    """The action model dropdown (an ad-hoc per-run ``override``) is a deliberate one-off
    and must beat the standing per-action config — the regression these tests lock in."""

    async def test_override_beats_per_action_provider_config(self, monkeypatch) -> None:
        # The row pins draft → ollama/qwen2.5 (a standing preference). The user then
        # picks a different model from the dropdown for THIS run.
        _patch_repo(
            monkeypatch,
            LLMSettings(
                provider="fake",
                model="global",
                ollama_base_url="http://x:11434",
                action_config={"draft": {"provider": "ollama", "model": "qwen2.5"}},
            ),
        )
        default = FakeLLM()
        override = FakeLLM()  # a DISTINCT instance standing in for the picked model
        provider, _ = await comp._action_provider_and_prompt(
            object(), "draft", default, override=override
        )
        # The dropdown wins: not the per-action OllamaProvider, not the default.
        assert provider is override
        assert not isinstance(provider, OllamaProvider)

    async def test_override_keeps_action_prompt_template(self, monkeypatch) -> None:
        # A model dropdown changes which model answers, not the template — so an override
        # still runs under the action's configured prompt.
        _patch_repo(
            monkeypatch,
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"prompt": "Write it: {profile}"}},
            ),
        )
        override = FakeLLM()
        provider, prompt = await comp._action_provider_and_prompt(
            object(), "draft", FakeLLM(), override=override
        )
        assert provider is override
        assert prompt == "Write it: {profile}"

    async def test_override_wins_with_no_settings_row(self, monkeypatch) -> None:
        _patch_repo(monkeypatch, None)
        default = FakeLLM()
        override = FakeLLM()
        provider, prompt = await comp._action_provider_and_prompt(
            object(), "research", default, override=override
        )
        assert provider is override
        assert prompt is None


class TestResolveOptionalOverride:
    """The shared both-present guard the action endpoints + background now route through
    (replacing three copy-pasted ``if body.provider and body.model`` blocks)."""

    @pytest.mark.parametrize(
        ("provider", "model"),
        [(None, None), ("ollama", None), (None, "qwen2.5"), ("", "qwen2.5"), ("ollama", "")],
    )
    async def test_partial_or_absent_returns_none(
        self, monkeypatch, provider, model  # noqa: ANN001
    ) -> None:
        _patch_repo(monkeypatch, LLMSettings(provider="ollama", model="m"))
        assert await comp.resolve_optional_override(object(), provider, model) is None

    async def test_both_present_builds_the_provider(self, monkeypatch) -> None:
        _patch_repo(
            monkeypatch,
            LLMSettings(provider="fake", model="m", ollama_base_url="http://x:11434"),
        )
        provider = await comp.resolve_optional_override(object(), "ollama", "qwen2.5")
        assert isinstance(provider, OllamaProvider)


class TestActionHasProviderOverride:
    def test_prompt_only_is_not_a_provider_override(self) -> None:
        stored = LLMSettings(
            provider="ollama",
            model="m",
            action_config={"draft": {"prompt": "x"}},
        )
        # A prompt-only override must NOT force us off the injected default provider.
        assert comp._action_has_provider_override(stored, "draft") is False

    def test_model_override_counts(self) -> None:
        stored = LLMSettings(
            provider="ollama", model="m", action_config={"draft": {"model": "y"}}
        )
        assert comp._action_has_provider_override(stored, "draft") is True

    def test_absent_action_is_false(self) -> None:
        stored = LLMSettings(provider="ollama", model="m", action_config={})
        assert comp._action_has_provider_override(stored, "draft") is False
