"""ClearApiKey use case (FR-18 — data management & deletion; FR-14).

Nulls the stored cloud-provider API key on the single ``app_settings`` row,
leaving everything else (provider/model, Ollama base URL, the Gmail token + poll
cursor) untouched. This is **distinct from disconnecting Gmail** (a separate token,
FR-02): clearing the LLM key never touches the mailbox connection, and vice versa.

Each provider maps to its own key column:
- ``gemini`` → ``gemini_api_key`` (the FR-18 cloud key).
- ``anthropic`` → ``anthropic_api_key`` (the other stored cloud key).
- ``ollama`` → no key exists, so the call is a harmless **no-op** (not an error).

Clearing is **idempotent**: an already-unset key, a no-key provider, or no saved
row at all all return ``ok=True`` (with ``cleared=False``) rather than raising —
the FR-18 "harmless no-op, never a 500" rule. An unknown provider is the only
failure (``ok=False``). Depends only on the ``SettingsRepository`` port, so it is
unit-tested against the in-memory fake.
"""

from dataclasses import replace

from features.settings.application.ports.outbound import SettingsRepository
from features.settings.domain.models import ClearKeyResult

# Provider → the ``LLMSettings`` field holding its stored key. Providers absent
# from this map (e.g. ``ollama``) have no key to clear.
_KEY_FIELD_BY_PROVIDER = {
    "gemini": "gemini_api_key",
    "anthropic": "anthropic_api_key",
}
# Providers that are valid but hold no API key — clearing is a deliberate no-op.
_KEYLESS_PROVIDERS = frozenset({"ollama", "fake"})


class ClearApiKey:
    """Remove the stored cloud API key for a provider (FR-18 / FR-14)."""

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def execute(self, provider: str) -> ClearKeyResult:
        name = provider.strip().lower()

        # Keyless provider (Ollama): nothing to clear — a clean no-op, not an error.
        if name in _KEYLESS_PROVIDERS:
            return ClearKeyResult(ok=True, provider=name, cleared=False)

        field = _KEY_FIELD_BY_PROVIDER.get(name)
        if field is None:
            return ClearKeyResult(
                ok=False,
                provider=name,
                cleared=False,
                error=f"Unknown provider '{provider}'.",
            )

        current = await self._settings.get()
        # No saved row, or the key is already unset → idempotent no-op.
        if current is None or getattr(current, field) is None:
            return ClearKeyResult(ok=True, provider=name, cleared=False)

        await self._settings.upsert(replace(current, **{field: None}))
        return ClearKeyResult(ok=True, provider=name, cleared=True)
