"""Runtime LLM provider + prompt resolution (SET-1 / FR-14 / ADR-001 / ADR-015).

This is the seam that makes the UI provider switch take effect without an app
restart, and the seam FR-14 generalises to **per AI action**. Each canonical action
(ADR-015: ``filter`` / ``extract`` / ``research`` / ``draft`` / ``ai_edit``) resolves
its OWN ``{provider, model, prompt}`` from the ``llm_action_config`` map on the single
``app_settings`` row, falling back to the **global default** (the row's
``provider`` / ``model``) for every key it does not set. An empty / absent map
reproduces today's single-provider behaviour exactly.

``resolve_provider_for_action`` is the generalised core:

- It reads the ``app_settings`` row and the action's sparse override, then builds the
  provider with the per-action ``provider`` / ``model`` overriding the global default
  (unset keys inherit it).
- ``filter`` keeps its cheap-model bias (ADR-014): when the action sets no explicit
  ``model``, its default model is the ``TRIAGE_MODEL`` env var (falling back to the
  global model) so bulk triage can run cheaper than extraction.
- With no settings row it falls back to the env-driven
  ``build_llm_provider(get_settings())`` so a fresh install still boots in the
  configured (default ``fake``) mode.

``resolve_llm_provider`` (the global default) and ``resolve_triage_provider`` (the
``filter`` action) are kept as thin wrappers so their existing callers are unchanged.

``resolve_prompt_for_action`` returns the per-action prompt-override TEMPLATE (or
``None`` → the action's built-in prompt); the prompt builders apply it.

It depends only on the ``SettingsRepository`` port and the factory, so it is
unit-tested against the in-memory fake. ``build_provider`` and ``build_llm_provider``
are imported at module level so tests can monkeypatch either on this module.
"""

import os

from features.settings.application.ports.outbound import SettingsRepository
from features.settings.domain.models import LLMSettings
from shared.llm.actions import LLMAction
from shared.llm.factory import build_llm_provider, build_provider
from shared.llm.port import LLMProvider

# Env var naming a cheaper/faster model for the bulk triage step (FR-02 / ADR-014).
# Empty → the ``filter`` action's default model is the same as everything else.
_TRIAGE_MODEL_ENV = "TRIAGE_MODEL"


def _action_override(settings: LLMSettings, action: str) -> dict[str, str]:
    """The sparse per-action override for ``action`` (empty when none is configured)."""
    entry = settings.action_config.get(action)
    return entry if isinstance(entry, dict) else {}


def _default_model_for_action(settings: LLMSettings, action: str) -> str:
    """The action's DEFAULT model before any explicit per-action override.

    Everything inherits the global ``settings.model``; ``filter`` additionally honours
    the ``TRIAGE_MODEL`` env var (ADR-014) so the bulk relevance pass can be cheaper.
    """
    if action == LLMAction.filter.value:
        return os.environ.get(_TRIAGE_MODEL_ENV, "").strip() or settings.model
    return settings.model


def _build_for_action(settings: LLMSettings, action: str) -> LLMProvider:
    """Build the provider for ``action`` from the row + its sparse override (FR-14).

    The per-action ``provider`` / ``model`` override the global default; unset keys
    inherit it (the global ``provider`` and the action's default model). Keys / base
    URL are always the row's (a per-action override never carries secrets).
    """
    override = _action_override(settings, action)
    provider = (override.get("provider") or "").strip() or settings.provider
    model = (override.get("model") or "").strip() or _default_model_for_action(
        settings, action
    )
    return build_provider(
        provider,
        model,
        gemini_api_key=settings.gemini_api_key,
        ollama_base_url=settings.ollama_base_url,
    )


async def resolve_provider_for_action(
    repo: SettingsRepository, action: str
) -> LLMProvider:
    """Resolve the active provider for one AI action (FR-14 / ADR-015).

    Reads ``llm_action_config[action]`` and builds the provider with the per-action
    ``provider`` / ``model`` overriding the global default; unset keys inherit the
    default (sparse). ``filter`` keeps honouring ``TRIAGE_MODEL`` as its default model
    when no explicit override is set. With no settings row, falls back to the
    env-driven provider so a fresh install still boots.
    """
    settings = await repo.get()
    if settings is None:
        from app.settings import get_settings

        return build_llm_provider(get_settings())
    return _build_for_action(settings, action)


async def resolve_prompt_for_action(
    repo: SettingsRepository, action: str
) -> str | None:
    """Resolve the per-action prompt-override TEMPLATE, or ``None`` for the built-in.

    Returns the stored ``llm_action_config[action]["prompt"]`` when it is a non-blank
    string; otherwise ``None`` so the action uses its built-in default prompt. With no
    settings row there is never an override.
    """
    settings = await repo.get()
    if settings is None:
        return None
    prompt = _action_override(settings, action).get("prompt")
    if isinstance(prompt, str) and prompt.strip():
        return prompt
    return None


async def resolve_llm_provider(repo: SettingsRepository) -> LLMProvider:
    """Resolve the GLOBAL-DEFAULT provider from the settings row, else from env.

    The default for any action with no override; re-expressed over
    ``resolve_provider_for_action`` so the single resolution path is shared. ``extract``
    carries no per-action default-model bias, so it stands in for "the global default
    provider/model" exactly as before.
    """
    return await resolve_provider_for_action(repo, LLMAction.extract.value)


async def resolve_triage_provider(repo: SettingsRepository) -> LLMProvider:
    """Resolve the provider for the **cheap triage** step (FR-02 / ADR-014 / ``filter``).

    Thin wrapper over ``resolve_provider_for_action`` for the ``filter`` action: same
    provider + keys as the global default, but the model defaults to ``TRIAGE_MODEL``
    (when set) so bulk "is this a job?" classification can run on a cheaper/faster model
    than extraction — unless a per-action ``filter`` override pins an explicit model.
    """
    return await resolve_provider_for_action(repo, LLMAction.filter.value)
