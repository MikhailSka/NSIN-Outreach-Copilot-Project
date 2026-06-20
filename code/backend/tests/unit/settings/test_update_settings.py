"""Unit tests for the UpdateSettings use-case (SET-1).

UpdateSettings is a PARTIAL update over the single runtime LLM-settings row: a
caller passes only the fields it wants to change, and — crucially for secrets —
a blank/``None`` value for an API key NEVER wipes a key already stored. This is
what lets the masked ``PUT /settings`` round-trip safely (the UI never re-sends
the real key, only a blank, so the stored key must survive).

Scenarios:
- A non-empty value overwrites the stored value.
- A ``None`` / blank value leaves the stored value untouched (keys + scalars).
- Updating with no prior row creates one from the provided fields + defaults.
- Only the provided fields change; the rest are preserved.
"""

import pytest

from features.settings.application.use_cases.update_settings import UpdateSettings
from features.settings.domain.models import LLMSettings
from tests.fakes.settings_fakes import InMemorySettingsRepository

pytestmark = pytest.mark.asyncio


def _make_uc(repo: InMemorySettingsRepository) -> UpdateSettings:
    return UpdateSettings(settings=repo)


class TestUpdateSettingsCreatesRow:
    async def test_creates_row_when_none_exists(self) -> None:
        repo = InMemorySettingsRepository()
        uc = _make_uc(repo)
        result = await uc.execute(provider="ollama", model="qwen2.5")
        assert result.provider == "ollama"
        assert result.model == "qwen2.5"

    async def test_unset_fields_fall_back_to_domain_defaults(self) -> None:
        repo = InMemorySettingsRepository()
        uc = _make_uc(repo)
        result = await uc.execute(provider="ollama")
        # ollama_base_url not provided → domain default, never None.
        assert result.ollama_base_url


class TestUpdateSettingsPartialOverwrite:
    async def test_non_empty_provider_overwrites(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="claude-sonnet-4")
        )
        uc = _make_uc(repo)
        result = await uc.execute(provider="gemini")
        assert result.provider == "gemini"

    async def test_unprovided_model_is_preserved(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="fake", model="keep-this-model")
        )
        uc = _make_uc(repo)
        result = await uc.execute(provider="ollama")
        assert result.model == "keep-this-model"

    async def test_ollama_base_url_is_updated(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        uc = _make_uc(repo)
        result = await uc.execute(ollama_base_url="http://x:11434")
        assert result.ollama_base_url == "http://x:11434"

    async def test_ollama_device_is_updated(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5")
        )
        uc = _make_uc(repo)
        result = await uc.execute(ollama_device="cpu")
        assert result.ollama_device == "cpu"

    async def test_ollama_device_defaults_to_gpu(self) -> None:
        # An unset device on a fresh row falls back to the GPU domain default.
        repo = InMemorySettingsRepository()
        uc = _make_uc(repo)
        result = await uc.execute(provider="ollama")
        assert result.ollama_device == "gpu"

    async def test_unprovided_device_is_preserved(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="qwen2.5", ollama_device="cpu")
        )
        uc = _make_uc(repo)
        # A PUT that omits the device must leave the stored "cpu" choice intact.
        result = await uc.execute(model="qwen2.5:14b")
        assert result.ollama_device == "cpu"


class TestUpdateSettingsNeverWipesStoredKey:
    async def test_anthropic_key_set_then_blank_keeps_it(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="claude_code",
                model="claude-sonnet-4",
                anthropic_api_key="sk-stored",
            )
        )
        uc = _make_uc(repo)
        # A PUT with no key (blank) must not erase the stored secret.
        result = await uc.execute(model="claude-3-5-haiku", anthropic_api_key=None)
        assert result.anthropic_api_key == "sk-stored"

    async def test_empty_string_key_does_not_wipe(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="claude_code",
                model="claude-sonnet-4",
                anthropic_api_key="sk-stored",
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(anthropic_api_key="")
        assert result.anthropic_api_key == "sk-stored"

    async def test_whitespace_only_key_does_not_wipe(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="gemini",
                model="gemini-1.5-flash",
                gemini_api_key="g-stored",
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(gemini_api_key="   ")
        assert result.gemini_api_key == "g-stored"

    async def test_non_empty_key_overwrites_stored_key(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="claude_code",
                model="claude-sonnet-4",
                anthropic_api_key="sk-old",
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(anthropic_api_key="sk-new")
        assert result.anthropic_api_key == "sk-new"

    async def test_new_key_is_stripped_before_store(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="claude_code", model="claude-sonnet-4")
        )
        uc = _make_uc(repo)
        result = await uc.execute(anthropic_api_key="  sk-padded  ")
        assert result.anthropic_api_key == "sk-padded"


class TestUpdateSettingsActionConfig:
    """FR-14: the sparse per-action override merge (set / clear / revert)."""

    async def test_sets_a_per_action_override(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="m")
        )
        uc = _make_uc(repo)
        result = await uc.execute(
            action_config={"draft": {"provider": "gemini", "model": "gemini-1.5-pro"}}
        )
        assert result.action_config["draft"] == {
            "provider": "gemini",
            "model": "gemini-1.5-pro",
        }

    async def test_merges_into_existing_entry_without_dropping_keys(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"model": "old", "prompt": "P"}},
            )
        )
        uc = _make_uc(repo)
        # Only ``model`` is sent → ``prompt`` must survive.
        result = await uc.execute(action_config={"draft": {"model": "new"}})
        assert result.action_config["draft"] == {"model": "new", "prompt": "P"}

    async def test_blank_value_clears_just_that_key(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"model": "keep", "prompt": "drop-me"}},
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(action_config={"draft": {"prompt": ""}})
        # The prompt key is cleared; the model override stays.
        assert result.action_config["draft"] == {"model": "keep"}

    async def test_emptying_an_override_reverts_action_to_default(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"model": "only"}},
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(action_config={"draft": {"model": ""}})
        # The whole entry is gone → the action falls back to the global default.
        assert "draft" not in result.action_config

    async def test_other_actions_untouched(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"filter": {"model": "cheap"}},
            )
        )
        uc = _make_uc(repo)
        result = await uc.execute(action_config={"draft": {"model": "strong"}})
        # A request that names only ``draft`` leaves ``filter`` exactly as it was.
        assert result.action_config["filter"] == {"model": "cheap"}
        assert result.action_config["draft"] == {"model": "strong"}

    async def test_omitting_action_config_leaves_it_unchanged(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(
                provider="ollama",
                model="m",
                action_config={"draft": {"model": "keep"}},
            )
        )
        uc = _make_uc(repo)
        # A PUT that changes only the global model and omits action_config entirely.
        result = await uc.execute(model="m2")
        assert result.action_config == {"draft": {"model": "keep"}}

    async def test_unknown_action_id_is_ignored(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(provider="ollama", model="m")
        )
        uc = _make_uc(repo)
        result = await uc.execute(action_config={"bogus": {"model": "x"}})
        assert "bogus" not in result.action_config


class TestUpdateSettingsPersists:
    async def test_result_is_stored_in_repo(self) -> None:
        repo = InMemorySettingsRepository()
        uc = _make_uc(repo)
        await uc.execute(provider="ollama", model="qwen2.5")
        stored = await repo.get()
        assert stored is not None
        assert stored.provider == "ollama"

    async def test_second_update_preserves_prior_key(self) -> None:
        repo = InMemorySettingsRepository()
        uc = _make_uc(repo)
        await uc.execute(provider="claude_code", anthropic_api_key="sk-first")
        # Second PUT changes only the model, sends no key.
        result = await uc.execute(model="claude-3-5-haiku")
        assert result.anthropic_api_key == "sk-first"
        assert result.model == "claude-3-5-haiku"
