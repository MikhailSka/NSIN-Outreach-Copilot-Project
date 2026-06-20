"""StartPullModel use case (SET-2 / FR-14 background pull).

Replaces the old blocking ``PullModel`` (which held the request for up to 10
minutes) with a fire-and-forget start: it kicks off the download on a background
``asyncio.Task`` and returns immediately, so the HTTP request never blocks on a
multi-gigabyte pull. Live progress is written to the :class:`PullProgressStore`
and read by the ``GET /settings/ollama/pull/progress`` poll endpoint.

A returned ``PullResult(ok=True)`` here means "the pull was *started*", not
"finished" — the final success/failure is observed via the progress store. The
old ``PullModel`` is kept (unused) for now.
"""

import asyncio

from features.settings.application.ports.outbound import (
    ModelCatalog,
    SettingsRepository,
)
from features.settings.application.pull_progress import PullProgressStore
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import PullResult


class StartPullModel:
    """Start a background Ollama model download and report progress (SET-2)."""

    def __init__(
        self,
        settings: SettingsRepository,
        catalog: ModelCatalog,
        store: PullProgressStore,
    ) -> None:
        self._settings = settings
        self._catalog = catalog
        self._store = store

    async def execute(self, model: str) -> PullResult:
        tag = model.strip()
        if not tag:
            return PullResult(
                ok=False, model=tag, error="Enter a model name to download."
            )
        effective = await GetSettings(self._settings).execute()
        base_url = effective.ollama_base_url
        self._store.begin(tag)
        # Fire-and-forget: the request returns now while the pull streams in the
        # background; ``track_task`` keeps a strong ref so the loop survives.
        task = asyncio.create_task(self._run(base_url, tag))
        self._store.track_task(tag, task)
        return PullResult(ok=True, model=tag, error=None)

    async def _run(self, base_url: str, model: str) -> None:
        """Drive the streaming pull, recording each event into the store.

        Translates Ollama's progress stream into store updates. An error event
        (or any raised exception — unreachable host, mid-stream failure) finishes
        the pull as ``ok=False``; reaching the end of the stream finishes it as
        ``ok=True`` (a final ``{"status": "success"}`` simply ends the loop).
        Never raises — it runs detached, so failures are reported via the store.
        """
        try:
            async for event in self._catalog.pull_ollama_model_stream(
                base_url, model
            ):
                if event.get("error"):
                    self._store.finish(
                        model, ok=False, error=str(event["error"])
                    )
                    return
                self._store.update(
                    model,
                    status=str(event.get("status", "")),
                    completed=int(event.get("completed", 0) or 0),
                    total=int(event.get("total", 0) or 0),
                )
            self._store.finish(model, ok=True, error=None)
        except Exception as exc:  # noqa: BLE001 - report via store, never propagate
            self._store.finish(model, ok=False, error=str(exc))
