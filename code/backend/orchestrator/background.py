"""Background scheduler for the per-message pipeline (ADR-006, asynchronous).

ADR-006 moved the extract → research → draft pipeline OFF the request that ingests
a message. ``POST /messages`` (and the re-analyze endpoint) now persist the
conversation, flip its ``analysis_status`` to ``"analyzing"``, and hand the actual
AI run to :func:`schedule_pipeline`, returning immediately. The UI reflects the
persisted status on any page load and live-updates by polling
``GET /conversations/{id}/analysis-status``.

Design notes:

- **Fresh session per task.** A background task outlives the request, so it must NOT
  borrow the request-scoped ``AsyncSession`` (which closes when the request ends).
  ``_run`` opens its own session from ``get_sessionmaker()`` and owns its transaction
  (commit on success). This mirrors the fire-and-forget pull in ``StartPullModel``.
- **Fresh provider per task.** For the same reason the LLM provider is resolved from
  the settings row over that fresh session — exactly how the request path resolves it
  via ``Depends(get_llm_provider)`` — so the dashboard provider switch is honoured.
- **Strong task refs.** ``asyncio.create_task`` only holds a weak reference to the
  task; without a strong ref the loop may GC a still-running task. We keep every task
  in a module-level set and discard it from an ``add_done_callback`` (the documented
  pattern).
- **The returned task is the test seam.** ``schedule_pipeline`` *returns* the created
  task so a test can ``await`` it and drive the pipeline deterministically (no sleeps).
  The endpoint ignores the return value.
- **Graceful degradation is preserved (NFR-04).** The orchestrator already degrades
  every stage and never raises in practice, so a normal run always ends ``"ready"`` —
  partial artefacts and all. ``"failed"`` is reserved for an INFRASTRUCTURE-level crash
  (e.g. the DB/session itself failing): we roll back and best-effort write ``"failed"``
  from a *second* fresh session so the UI can show a "re-run" hint. The captured
  conversation + message are never touched by the pipeline, so nothing is lost.

Process-local caveat (acceptable per ADR-010, single-user/local): a task lives only in
this process. If the app restarts mid-run, the in-flight task is lost and the row stays
``"analyzing"`` until the user triggers a re-analyze. That trade-off is recorded in
ADR-006.
"""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from shared.db.engine import get_sessionmaker

logger = logging.getLogger(__name__)

# Persisted async-pipeline status values (kept here so the scheduler and the endpoints
# agree on the exact strings the ``analysis_status`` column stores).
STATUS_ANALYZING = "analyzing"
STATUS_READY = "ready"
STATUS_FAILED = "failed"

# Strong references to in-flight tasks so the event loop does not GC a running task.
_tasks: set[asyncio.Task[None]] = set()


def schedule_pipeline(
    conversation_id: UUID, *, provider: str | None = None, model: str | None = None
) -> asyncio.Task[None]:
    """Run the pipeline for ``conversation_id`` on a background task and return it.

    Creates an ``asyncio.Task`` for :func:`_run`, keeps a strong reference to it (and
    discards it when done), and returns it. The endpoint fires-and-forgets; tests
    ``await`` the returned task to run the pipeline deterministically. An optional
    ``(provider, model)`` runs this pass with an ad-hoc model override (FR-14, the
    "reanalyze with model X" dropdown) instead of the configured default.
    """
    task: asyncio.Task[None] = asyncio.create_task(
        _run(conversation_id, provider=provider, model=model)
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def _run(
    conversation_id: UUID, *, provider: str | None = None, model: str | None = None
) -> None:
    """Execute one pipeline pass for a conversation, persisting the final status.

    Opens a FRESH session, resolves the LLM provider + web adapter the same way the
    request path does, runs the orchestrator, sets ``analysis_status="ready"`` and
    commits. Never raises — it runs detached. An infrastructure-level failure rolls
    back and best-effort records ``"failed"`` from a second fresh session so the UI can
    surface a re-run hint (the pipeline itself degrades gracefully, NFR-04). When an
    ad-hoc ``(provider, model)`` override is given (FR-14), the whole pass runs on that
    model instead of the configured default.
    """
    # Imported lazily to avoid an import cycle: composition imports the orchestrator,
    # which would otherwise import composition at module load.
    from app.composition import (
        get_web_research,
        make_conversation_repository,
        make_pipeline_orchestrator,
        resolve_llm_provider_from_session,
        resolve_optional_override,
    )

    sessionmaker = get_sessionmaker()
    try:
        async with sessionmaker() as session:
            llm = await resolve_llm_provider_from_session(session)
            override = await resolve_optional_override(session, provider, model)
            web = get_web_research()
            orchestrator = await make_pipeline_orchestrator(
                session, llm, web, override=override
            )
            await orchestrator.run(conversation_id=conversation_id)
            await make_conversation_repository(session).set_analysis_status(
                conversation_id, STATUS_READY
            )
            await session.commit()
    except Exception:  # noqa: BLE001 — detached task: record + log, never propagate
        logger.exception(
            "Background pipeline crashed for conversation %s", conversation_id
        )
        await _mark_failed(conversation_id)


async def _mark_failed(conversation_id: UUID) -> None:
    """Best-effort: record ``analysis_status="failed"`` on its own fresh session.

    Used only on an infrastructure-level crash of :func:`_run`. Runs on a brand-new
    session/transaction (the original was rolled back / unusable) and swallows any
    further error — if even this write fails the row simply stays ``"analyzing"`` until
    a re-analyze, which is the documented restart behaviour anyway."""
    from app.composition import make_conversation_repository

    sessionmaker = get_sessionmaker()
    try:
        async with sessionmaker() as session:
            await make_conversation_repository(session).set_analysis_status(
                conversation_id, STATUS_FAILED
            )
            await session.commit()
    except Exception:  # noqa: BLE001 — last-ditch; nothing else to do
        logger.exception(
            "Could not record failed status for conversation %s", conversation_id
        )
