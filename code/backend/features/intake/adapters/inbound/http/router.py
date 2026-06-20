"""HTTP boundary for the intake feature (ADR-003 inbound adapter).

Responsibilities:

1. **Re-export the FR-03 paste schemas.** The ``POST /messages`` *route* lives in the
   orchestrator because ingesting a pasted message also triggers the synchronous
   pipeline (ADR-006). Intake owns ``IngestPaste`` + the ``PasteRequest`` /
   ``PasteResponse`` schemas (imported by the orchestrator).

2. **Incremental sync — ``POST /intake/poll`` (blocking) + ``POST /intake/sync/start`` +
   ``GET /intake/sync/progress`` (background).** Both poll the read-only mail port for
   mail after the stored cursor, classify each (FR-04), and capture or read-and-discard
   it; the new cursor is persisted. ``POST /intake/poll`` runs inline and returns the
   counts (an unconfigured Gmail surfaces as 503). ``POST /intake/sync/start`` instead
   schedules the same ``SyncMailbox`` on a FRESH-session background task (ADR-014, like
   the SET-2 pull / ADR-006 pipeline) and returns immediately; the client polls
   ``GET /intake/sync/progress`` for the per-message progress bar (``processed`` /
   ``found``) and the final outcome — including a recorded Gmail-not-connected / auth
   error rather than a request-time 503.

3. **Staged history import — ``POST /intake/gmail/import/{load,triage,analyze}`` +
   ``GET …/status``.** The first-sync history import (FR-02 / ADR-014), split into
   small client-driven batches so each request is short regardless of model speed:
   **Load** stages raw mail (no AI, needs Gmail → can 503), **Triage** classifies
   pending rows, **Analyze** runs the deep pipeline on relevant rows. ``status`` returns
   the per-stage counts that drive the progress bar. The mail / LLM / web seams are
   injected via ``Depends`` so tests override them and never touch the network.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    get_llm_provider,
    get_mail_provider,
    get_sync_progress_store,
    get_triage_llm_provider,
    get_web_research,
    make_analyze_imported_batch,
    make_dedupe_conversations,
    make_get_import_status,
    make_load_gmail_batch,
    make_sync_mailbox,
    make_triage_imported_batch,
)
from features.intake.adapters.inbound.http.schemas import (  # noqa: F401
    ImportCountsModel,
    ImportLoadRequest,
    ImportLoadResponse,
    ImportStageRequest,
    ImportStageResponse,
    PasteRequest,
    PasteResponse,
    PollResponse,
    SyncProgressResponse,
    SyncStartResponse,
)
from features.intake.application.background_sync import schedule_sync
from features.intake.application.ports.outbound import ImportCounts
from features.intake.application.sync_progress import SyncProgressStore
from features.research.application.ports.outbound import WebResearchPort
from shared.db.engine import get_session
from shared.llm.port import LLMProvider
from shared.mail.port import MailPort

router = APIRouter(tags=["intake"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]
TriageLLMDep = Annotated[LLMProvider, Depends(get_triage_llm_provider)]
WebDep = Annotated[WebResearchPort, Depends(get_web_research)]
MailDep = Annotated[MailPort, Depends(get_mail_provider)]
SyncProgressStoreDep = Annotated[
    SyncProgressStore, Depends(get_sync_progress_store)
]


def _counts_model(counts: ImportCounts) -> ImportCountsModel:
    return ImportCountsModel(
        total=counts.total,
        pending=counts.pending,
        relevant=counts.relevant,
        not_relevant=counts.not_relevant,
        analyzed=counts.analyzed,
        done=counts.done,
    )


@router.post("/intake/poll", response_model=PollResponse)
async def poll_intake(
    session: SessionDep,
    llm: LLMDep,
    web: WebDep,
    mail: MailDep,
) -> PollResponse:
    """Incremental sync: capture mail received since the last sync (FR-02 + ADR-014).

    Fetches only messages after the stored cursor: for each, skip if already ingested
    (idempotent), classify (FR-04), then capture recruitment messages (open/attach a
    conversation and run the pipeline) or read-and-discard confident non-recruitment
    noise. The new cursor is persisted. A mail-provider auth/poll failure
    (``ProviderError``) is surfaced; an unconfigured Gmail (``ConfigurationError`` from
    ``get_mail_provider``) maps to 503. The first-sync **history import** uses the
    staged ``/intake/gmail/import/*`` routes instead.
    """
    sync_mailbox = await make_sync_mailbox(session, llm, web, mail)
    result = await sync_mailbox.execute()
    return PollResponse(
        captured=result.captured,
        discarded=result.discarded,
        skipped=result.skipped,
        new_cursor=result.new_cursor,
    )


@router.post("/intake/sync/start", response_model=SyncStartResponse)
async def start_sync(store: SyncProgressStoreDep) -> SyncStartResponse:
    """Start an incremental Gmail sync in the BACKGROUND and return at once (ADR-014).

    The non-blocking counterpart to ``POST /intake/poll``: it marks the in-memory
    progress store "running" and schedules ``SyncMailbox`` on a FRESH session (the
    background task resolves the mail / LLM / web seams itself — see
    ``features.intake.application.background_sync``), so a slow inbox never holds the
    request open. The UI then polls ``GET /intake/sync/progress`` for live progress and
    the final outcome. A missing Gmail connection or an auth/poll failure is NOT a 503
    here — the background task records it on the store as ``done, ok=False, error=…`` so
    the progress poll surfaces it. ``POST /intake/poll`` (blocking) stays available for
    callers/tests that want the counts inline.

    Idempotent against a double-start: if a sync is already in flight, this is a no-op
    that returns ``started=False`` rather than spawning a second task that would clobber
    the running one's progress (the UI also disables the button while running).
    """
    if store.snapshot().running:
        return SyncStartResponse(started=False)
    store.begin()
    schedule_sync(store)
    return SyncStartResponse(started=True)


@router.get("/intake/sync/progress", response_model=SyncProgressResponse)
async def sync_progress(store: SyncProgressStoreDep) -> SyncProgressResponse:
    """Report live progress of the background incremental sync (FR-02 / ADR-014).

    Polled by the UI after ``POST /intake/sync/start``. Reads the process-local progress
    store and maps the snapshot to the DTO — ``running`` while in flight, then ``done``
    with the final counts (and ``error`` on failure). When no sync has run (or progress
    was lost to a restart) it returns a not-running, not-done row rather than an error.
    Pure in-memory read; never raises.
    """
    progress = store.snapshot()
    return SyncProgressResponse(
        running=progress.running,
        processed=progress.processed,
        found=progress.found,
        captured=progress.captured,
        discarded=progress.discarded,
        skipped=progress.skipped,
        done=progress.done,
        ok=progress.ok,
        error=progress.error,
    )


@router.post("/intake/gmail/import/load", response_model=ImportLoadResponse)
async def import_load(
    body: ImportLoadRequest,
    session: SessionDep,
    mail: MailDep,
) -> ImportLoadResponse:
    """Stage 1 (Load): stage one page of the most-recent N messages raw, no AI.

    Needs the connected mailbox (503 if not). The client loops, passing
    ``next_page_token`` back, until ``done``.
    """
    result = await make_load_gmail_batch(session, mail).execute(
        limit=body.limit, page_token=body.page_token
    )
    return ImportLoadResponse(
        loaded=result.loaded,
        target=result.target,
        next_page_token=result.next_page_token,
        done=result.done,
    )


@router.post("/intake/gmail/import/triage", response_model=ImportStageResponse)
async def import_triage(
    session: SessionDep,
    llm: TriageLLMDep,
    body: ImportStageRequest | None = None,
) -> ImportStageResponse:
    """Stage 2 (Triage): classify one batch of pending rows with the CHEAP model."""
    uc = await make_triage_imported_batch(session, llm)
    result = (
        await uc.execute(batch_size=body.batch_size)
        if body is not None and body.batch_size is not None
        else await uc.execute()
    )
    return ImportStageResponse(
        processed=result.processed, counts=_counts_model(result.counts), done=result.done
    )


@router.post("/intake/gmail/import/analyze", response_model=ImportStageResponse)
async def import_analyze(
    session: SessionDep,
    llm: LLMDep,
    body: ImportStageRequest | None = None,
) -> ImportStageResponse:
    """Stage 3 (Consolidate): decompose relevant threads into chat conversations +
    extract job/status/info. No company research/draft — those are on-demand."""
    uc = await make_analyze_imported_batch(session, llm)
    result = (
        await uc.execute(batch_size=body.batch_size)
        if body is not None and body.batch_size is not None
        else await uc.execute()
    )
    return ImportStageResponse(
        processed=result.processed, counts=_counts_model(result.counts), done=result.done
    )


@router.get("/intake/gmail/import/status", response_model=ImportCountsModel)
async def import_status(session: SessionDep) -> ImportCountsModel:
    """The per-stage counts that drive the import progress bar (no side effects)."""
    counts = await make_get_import_status(session).execute()
    return _counts_model(counts)


@router.post("/intake/dedupe")
async def dedupe_conversations(session: SessionDep) -> dict[str, int]:
    """Unite split conversations by extracted identity (FR-11); returns the merge count.

    Run after a history import (and re-runnable any time): the same opportunity arriving
    as separate threads from different senders is merged into one conversation.
    Idempotent — a second call merges nothing. The matcher is conservative (a company
    must match plus a corroborating tie, and two different roles at one company never
    merge), so it errs toward leaving things apart.
    """
    result = await make_dedupe_conversations(session).execute()
    return {"merged": result.merged}
