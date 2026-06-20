"""PullModel use case (SET-2).

Downloads an Ollama model into the running server (``/api/pull``) using the
stored base URL, returning a structured
:class:`~features.settings.domain.models.PullResult` instead of raising so the UI
can show success or the failure reason (unreachable host, unknown tag). Only
Ollama supports a local pull; the hosted providers expose a fixed catalog.
"""

from features.settings.application.ports.outbound import (
    ModelCatalog,
    SettingsRepository,
)
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import PullResult


class PullModel:
    """Download an Ollama model into the configured local server (SET-2)."""

    def __init__(
        self, settings: SettingsRepository, catalog: ModelCatalog
    ) -> None:
        self._settings = settings
        self._catalog = catalog

    async def execute(self, model: str) -> PullResult:
        tag = model.strip()
        if not tag:
            return PullResult(
                ok=False, model=tag, error="Enter a model name to download."
            )
        effective = await GetSettings(self._settings).execute()
        try:
            await self._catalog.pull_ollama_model(effective.ollama_base_url, tag)
        except Exception as exc:  # noqa: BLE001 - report, never propagate
            return PullResult(ok=False, model=tag, error=str(exc))
        return PullResult(ok=True, model=tag, error=None)
