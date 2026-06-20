"""UpdateSettings use case (SET-1 / FR-14).

Applies a PARTIAL update to the single runtime LLM-settings row: a caller passes
only the fields it wants to change. The critical rule is about secrets — a
blank / ``None`` / whitespace-only API key NEVER overwrites a key already stored.
This is what lets the masked ``PUT /settings`` round-trip safely: the UI never
re-sends the real key (only a blank), so the stored key must survive.

Starts from the existing row (or env-default :class:`LLMSettings` when none
exists), overwrites only the provided non-empty values via
:func:`dataclasses.replace`, then upserts. New API keys are stripped before
storage. Depends only on the ``SettingsRepository`` port, so it is unit-tested
against the in-memory fake.

FR-14: it also accepts a SPARSE per-action override map (``action_config``). Only the
actions present in the request are touched; for each, only the keys present are merged
into the stored override, and a blank value for a key CLEARS just that key (so an action
can drop only its prompt). When an action's override becomes empty it is removed entirely
— reverting that action to the global default. Per-action keys never carry secrets.
"""

from dataclasses import replace
from typing import Any

from features.settings.application.ports.outbound import SettingsRepository
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import ActionConfig, LLMSettings
from shared.llm.actions import is_valid_action

# The per-action override keys FR-14 persists. ``provider`` / ``model`` redirect the
# action; ``prompt`` overrides its template. Unknown keys are ignored.
_ACTION_KEYS = ("provider", "model", "prompt")


def _has_value(value: str | None) -> bool:
    """True when ``value`` is a non-blank string (so it should overwrite)."""
    return bool(value and value.strip())


def _merge_action_config(
    current: ActionConfig, incoming: dict[str, dict[str, str | None]]
) -> ActionConfig:
    """Merge a sparse per-action override request into the stored map (FR-14).

    For each action in ``incoming`` (validated against the ADR-015 catalog), merge its
    present keys into the stored override: a non-blank value sets the key, a blank /
    ``None`` value clears just that key. An action whose merged override ends up empty is
    dropped (revert to the global default). Actions absent from ``incoming`` are left as
    they are, so a request only ever touches what it names.
    """
    merged: ActionConfig = {action: dict(entry) for action, entry in current.items()}
    for action, overrides in incoming.items():
        if not is_valid_action(action) or not isinstance(overrides, dict):
            continue  # ignore unknown action ids / malformed entries
        entry = dict(merged.get(action, {}))
        for key in _ACTION_KEYS:
            if key not in overrides:
                continue  # key not mentioned → leave whatever is stored
            value = overrides[key]
            if _has_value(value):
                entry[key] = value.strip()  # type: ignore[union-attr]
            else:
                entry.pop(key, None)  # blank → clear just this key
        if entry:
            merged[action] = entry
        else:
            merged.pop(action, None)  # emptied → revert this action to the default
    return merged


class UpdateSettings:
    """Persist a partial update to the runtime LLM settings (SET-1)."""

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def execute(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        ollama_base_url: str | None = None,
        ollama_device: str | None = None,
        anthropic_api_key: str | None = None,
        gemini_api_key: str | None = None,
        action_config: dict[str, dict[str, str | None]] | None = None,
    ) -> LLMSettings:
        # Start from the stored row, or env defaults when nothing is saved yet,
        # so a first-ever PUT still produces a complete, valid row.
        current = await self._settings.get()
        if current is None:
            current = await GetSettings(self._settings).execute()

        # ``Any``-valued so ``replace(**changes)`` type-checks against the mixed
        # field types of ``LLMSettings`` (mypy can't narrow **dict[str, str]).
        changes: dict[str, Any] = {}
        # Plain scalars: overwrite only when a non-blank value is supplied.
        if _has_value(provider):
            changes["provider"] = provider.strip()  # type: ignore[union-attr]
        if _has_value(model):
            changes["model"] = model.strip()  # type: ignore[union-attr]
        if _has_value(ollama_base_url):
            changes["ollama_base_url"] = ollama_base_url.strip()  # type: ignore[union-attr]
        if _has_value(ollama_device):
            changes["ollama_device"] = ollama_device.strip()  # type: ignore[union-attr]
        # Secrets: a blank value leaves the stored key untouched (never wiped);
        # a non-blank value replaces it (stripped of surrounding whitespace).
        if _has_value(anthropic_api_key):
            changes["anthropic_api_key"] = anthropic_api_key.strip()  # type: ignore[union-attr]
        if _has_value(gemini_api_key):
            changes["gemini_api_key"] = gemini_api_key.strip()  # type: ignore[union-attr]
        # FR-14: merge the sparse per-action overrides (only when the request carries
        # the map at all, so a PUT that omits it leaves the per-action config intact).
        if action_config is not None:
            changes["action_config"] = _merge_action_config(
                current.action_config, action_config
            )

        updated = replace(current, **changes)
        return await self._settings.upsert(updated)
