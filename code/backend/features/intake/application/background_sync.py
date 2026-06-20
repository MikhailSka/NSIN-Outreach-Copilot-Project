"""Background scheduler for the incremental Gmail sync (FR-02 / ADR-014, asynchronous).

ADR-014's incremental sync (``SyncMailbox``) used to run ON the request that triggered
it (``POST /intake/poll``), which blocks until every new message is classified +
captured — slow on a local model with a busy inbox, and with no progress feedback. This
module moves that work OFF the request (mirroring the SET-2 background pull and the
ADR-006 background pipeline): ``POST /intake/sync/start`` marks the in-memory
:class:`SyncProgressStore` "running", hands the sync to :func:`schedule_sync`, and
returns immediately; the UI polls ``GET /intake/sync/progress`` for live progress.

Design notes (identical in spirit to ``orchestrator.background``):

- **Fresh session per task.** A background task outlives the request, so it must NOT
  borrow the request-scoped ``AsyncSession`` (which closes when the request ends).
  :func:`_run` opens its own session from ``get_sessionmaker()`` and owns its transaction
  (commit on success) — exactly how ``orchestrator.background._run`` does.
- **Fresh providers per task.** The LLM / web / mail seams are resolved over that fresh
  session the same way the request path resolves them, so the dashboard provider switch
  and the connected Gmail token are honoured off-request.
- **Strong task refs.** ``asyncio.create_task`` only holds a weak reference; without a
  strong ref the loop may GC a still-running task. We keep every task in a module-level
  set and discard it from an ``add_done_callback`` (the documented pattern), AND the
  store holds the latest one too.
- **The returned task is the test seam.** :func:`schedule_sync` *returns* the created
  task so a test can ``await`` it and drive the sync deterministically (no sleeps). The
  endpoint ignores the return value.
- **Progress + outcome go to the store.** ``_run`` threads a per-message callback into
  the sync that advances the store, and records the final counts (or the error) via
  ``finish`` so the poll endpoint reports success/failure. It NEVER raises — it runs
  detached, so a ``ProviderError`` (e.g. Gmail auth expired) is caught and recorded as
  ``done, ok=False`` rather than crashing the loop.

Process-local caveat (acceptable per ADR-010, single-user/local): the task + progress
live only in this process. If the app restarts mid-sync the in-flight progress is lost;
the user just re-syncs (idempotent by ``external_id``). That trade-off matches ADR-006 /
ADR-010 and the SET-2 pull.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from features.intake.application.sync_progress import SyncProgressStore
from features.intake.application.use_cases.poll_and_capture import SyncProgressReport
from shared.db.engine import get_sessionmaker
from shared.errors import ConfigurationError, ProviderError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from shared.mail.port import MailPort

logger = logging.getLogger(__name__)

# Strong references to in-flight tasks so the event loop does not GC a running task.
_tasks: set[asyncio.Task[None]] = set()


def schedule_sync(store: SyncProgressStore) -> asyncio.Task[None]:
    """Run an incremental sync on a background task and return it (ADR-014).

    Creates an ``asyncio.Task`` for :func:`_run`, keeps a strong reference to it (in a
    module-level set discarded on completion, and on the store so it survives), and
    returns it. The endpoint fires-and-forgets; tests ``await`` the returned task to run
    the sync deterministically. The caller has already marked the store "running" via
    ``store.begin()`` so the very first progress poll (which may land before the first
    message is routed) already shows an active sync.
    """
    task: asyncio.Task[None] = asyncio.create_task(_run(store))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    store.track_task(task)
    return task


async def _run(store: SyncProgressStore) -> None:
    """Execute one incremental sync on a FRESH session, recording progress + outcome.

    Resolves the mail / LLM / web seams over a brand-new session (a background task must
    not borrow the request one), runs ``SyncMailbox`` with a per-message callback that
    advances ``store``, commits, and records the final counts via ``store.finish``. Never
    raises: a missing Gmail connection (``ConfigurationError``) or an auth/poll failure
    (``ProviderError``) is caught and recorded as a finished, failed sync so the UI can
    surface it; any other crash rolls back and is recorded likewise.
    """
    # Imported lazily to avoid an import cycle: composition imports this module's siblings
    # which would otherwise import composition at module load.
    from app.composition import (
        get_web_research,
        make_sync_mailbox,
        resolve_llm_provider_from_session,
    )

    def _on_progress(report: SyncProgressReport) -> None:
        store.advance(
            processed=report.processed,
            captured=report.captured,
            discarded=report.discarded,
            skipped=report.skipped,
            found=report.found,
        )

    sessionmaker = get_sessionmaker()
    try:
        async with sessionmaker() as session:
            mail = await _resolve_mail(session)
            llm = await resolve_llm_provider_from_session(session)
            web = get_web_research()
            sync = await make_sync_mailbox(session, llm, web, mail)
            result = await sync.execute(on_progress=_on_progress)
            await session.commit()
            store.finish(
                ok=True,
                captured=result.captured,
                discarded=result.discarded,
                skipped=result.skipped,
            )
    except (ConfigurationError, ProviderError) as exc:
        # Expected, surfaced failures (Gmail not connected / auth expired / poll failed):
        # record them on the store so the UI shows a clear message, don't crash the loop.
        logger.warning("Background Gmail sync could not complete: %s", exc)
        store.finish(
            ok=False, captured=0, discarded=0, skipped=0, error=str(exc)
        )
    except Exception:  # noqa: BLE001 — detached task: record + log, never propagate
        # An UNEXPECTED crash (not a surfaced Configuration/Provider error): log the full
        # traceback, but show the user a generic message (the raw error may be internal).
        logger.exception("Background Gmail sync crashed")
        store.finish(
            ok=False,
            captured=0,
            discarded=0,
            skipped=0,
            error="Sync failed unexpectedly.",
        )


async def _resolve_mail(session: AsyncSession) -> MailPort:
    """Resolve the connected Gmail adapter over a fresh session (background-safe).

    Mirrors the request-path ``get_mail_provider`` dependency: reads the stored OAuth
    token from the settings row and builds the read-only Gmail adapter, raising
    ``ConfigurationError`` when Gmail is not connected (caught by :func:`_run` and
    recorded as a failed sync). Kept here rather than imported from the router so the
    background task doesn't depend on FastAPI request plumbing.
    """
    from app.composition import make_settings_repository
    from shared.mail.adapters.gmail import GmailMail

    stored = await make_settings_repository(session).get()
    if stored is None or not stored.gmail_token:
        raise ConfigurationError(
            "Gmail is not connected; connect it in Settings or use paste intake"
        )
    return GmailMail(token_json=stored.gmail_token)
