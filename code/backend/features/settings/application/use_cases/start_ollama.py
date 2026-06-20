"""StartOllama use case (SET-2).

Boots the bundled Ollama container (via the :class:`OllamaEngine` port) and waits
until it answers before reporting success, so the UI's follow-up model-list call
isn't fired against a not-yet-ready server. Returns a structured
:class:`~features.settings.domain.models.StartResult` instead of raising — the UI
needs ``{ok, base_url, error}`` to auto-set the base URL or show why the start
failed.

Readiness is probed through the :class:`ModelCatalog` (the same ``/api/tags`` call
the dropdown uses). A slow first boot (image pull already done by ``ensure_running``)
does not fail the start — the container is up and the user can Refresh.

**Compute device (SET-2):** the device is read from the persisted ``ollama_device``
setting (default GPU when no row exists) and passed to the engine as ``use_gpu`` —
so the "Start Ollama" button boots the engine on the user's chosen device, and the
engine recreates the container when the choice changes.
"""

import asyncio

from features.settings.application.ports.outbound import (
    ModelCatalog,
    OllamaEngine,
    SettingsRepository,
)
from features.settings.domain.models import LLMSettings, StartResult

_READY_ATTEMPTS = 20
_READY_DELAY_SECONDS = 1.5


class StartOllama:
    """Start the bundled Ollama container and wait for it to answer (SET-2)."""

    def __init__(
        self,
        engine: OllamaEngine,
        catalog: ModelCatalog,
        settings: SettingsRepository,
    ) -> None:
        self._engine = engine
        self._catalog = catalog
        self._settings = settings

    async def execute(self) -> StartResult:
        # Read the persisted compute device (default GPU when no row is saved yet),
        # so the engine boots on the user's chosen device.
        stored = await self._settings.get() or LLMSettings()
        use_gpu = stored.ollama_device != "cpu"
        try:
            base_url = await self._engine.ensure_running(use_gpu=use_gpu)
        except Exception as exc:  # noqa: BLE001 - report, never propagate
            return StartResult(ok=False, error=str(exc))
        await self._wait_until_ready(base_url)
        return StartResult(ok=True, base_url=base_url)

    async def _wait_until_ready(self, base_url: str) -> None:
        for _ in range(_READY_ATTEMPTS):
            try:
                await self._catalog.list_ollama_models(base_url)
                return
            except Exception:  # noqa: BLE001 - not ready yet, keep polling
                await asyncio.sleep(_READY_DELAY_SECONDS)
        # Container is running but still warming up; the UI can Refresh shortly.
