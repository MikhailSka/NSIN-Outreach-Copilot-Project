"""GetSettings use case (SET-1).

Returns the effective LLM settings the rest of the app would use: the stored
``app_settings`` row when present, otherwise the env-derived defaults (so the
``GET /settings`` endpoint shows meaningful values before anything is saved).

It returns the RAW domain :class:`LLMSettings` (keys included) — masking to
``*_key_set`` booleans is the HTTP boundary's job, not the use-case's. Depends
only on the ``SettingsRepository`` port, so it is unit-tested against the
in-memory fake.
"""

from features.settings.application.ports.outbound import SettingsRepository
from features.settings.domain.models import LLMSettings


class GetSettings:
    """Read the current runtime LLM settings, falling back to env defaults."""

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def execute(self) -> LLMSettings:
        stored = await self._settings.get()
        if stored is not None:
            return stored
        return _env_defaults()


def _env_defaults() -> LLMSettings:
    """Build an ``LLMSettings`` reflecting the env config (no row saved yet).

    Keys are intentionally omitted here: the GET endpoint reports ``*_key_set``
    from the env separately, and the resolver uses the env path directly, so the
    use-case need not surface env secrets through the domain object.
    """
    from app.settings import get_settings

    s = get_settings()
    return LLMSettings(
        provider=s.llm_provider,
        model=s.llm_model,
        ollama_base_url=s.ollama_base_url,
    )
