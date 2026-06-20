"""ListModels use case (SET-2).

Reads the effective settings and asks the :class:`ModelCatalog` for the models
available to the *target* provider, returning a structured
:class:`~features.settings.domain.models.ModelListResult` instead of raising — the
UI needs ``{ok, provider, models, error}`` to populate a dropdown or explain why
it is empty.

The target provider defaults to the saved one but can be overridden by the caller
(the UI lists models for the *selected* provider, which may differ from what is
saved). Credentials always come from the stored settings: the user saves a key
once, then lists. A key-bearing provider whose key is not stored yet returns
``ok=False`` with a clear "save your key first" message rather than firing a
doomed API call.
"""

from collections.abc import Awaitable

from features.settings.application.ports.outbound import (
    ModelCatalog,
    SettingsRepository,
)
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import ModelListResult

_NO_KEY = "No {label} API key saved — save your key first, then refresh."


def _nonblank(value: str | None) -> str | None:
    """Return the value when it carries a non-blank string, else ``None``."""
    if value and value.strip():
        return value
    return None


class ListModels:
    """List the available models for a provider (SET-2 dropdown source)."""

    def __init__(
        self, settings: SettingsRepository, catalog: ModelCatalog
    ) -> None:
        self._settings = settings
        self._catalog = catalog

    async def execute(self, provider: str | None = None) -> ModelListResult:
        effective = await GetSettings(self._settings).execute()
        target = provider or effective.provider

        if target == "ollama":
            return await self._collect(
                target, self._catalog.list_ollama_models(effective.ollama_base_url)
            )
        if target == "gemini":
            key = _nonblank(effective.gemini_api_key)
            if key is None:
                return ModelListResult(
                    ok=False, provider=target, error=_NO_KEY.format(label="Gemini")
                )
            return await self._collect(
                target, self._catalog.list_gemini_models(key)
            )
        if target == "fake":
            # The internal probe provider has no catalog; report success/empty so
            # the UI simply shows no options rather than an error.
            return ModelListResult(ok=True, provider=target, models=())
        return ModelListResult(
            ok=False, provider=target, error=f"Unknown provider '{target}'."
        )

    @staticmethod
    async def _collect(
        target: str, awaitable: Awaitable[list[str]]
    ) -> ModelListResult:
        try:
            models = await awaitable
        except Exception as exc:  # noqa: BLE001 - report, never propagate
            return ModelListResult(ok=False, provider=target, error=str(exc))
        return ModelListResult(ok=True, provider=target, models=tuple(models))
