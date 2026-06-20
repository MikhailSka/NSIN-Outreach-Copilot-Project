"""RemoveModel use case (FR-18 — data management & deletion; FR-16 mirror).

Deletes an installed Ollama model from the running server (``/api/delete``) using
the stored base URL, returning a structured
:class:`~features.settings.domain.models.RemoveResult` instead of raising so the UI
can show success or the failure reason (unreachable host, unknown tag). The exact
mirror of :class:`~features.settings.application.use_cases.pull_model.PullModel`:
only Ollama has a local artifact to remove; the hosted providers expose a fixed
catalog with nothing to delete.
"""

from features.settings.application.ports.outbound import (
    ModelCatalog,
    SettingsRepository,
)
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import RemoveResult


class RemoveModel:
    """Remove an installed Ollama model from the configured local server (FR-18)."""

    def __init__(
        self, settings: SettingsRepository, catalog: ModelCatalog
    ) -> None:
        self._settings = settings
        self._catalog = catalog

    async def execute(self, model: str) -> RemoveResult:
        tag = model.strip()
        if not tag:
            return RemoveResult(
                ok=False, model=tag, error="Enter a model name to remove."
            )
        effective = await GetSettings(self._settings).execute()
        try:
            await self._catalog.remove_ollama_model(effective.ollama_base_url, tag)
        except Exception as exc:  # noqa: BLE001 - report, never propagate
            return RemoveResult(ok=False, model=tag, error=str(exc))
        return RemoveResult(ok=True, model=tag, error=None)
