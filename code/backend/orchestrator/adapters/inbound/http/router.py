"""HTTP router for ``POST /messages`` — ingest + schedule the pipeline (ADR-006).

This is the coordination entry point: a pasted recruiter message comes in, intake
(FR-03) opens the conversation and stores the verbatim inbound message, the route
flips the conversation's ``analysis_status`` to ``"analyzing"`` and hands the AI
pipeline (extract → research → draft) to a BACKGROUND task, then returns the 201
immediately (ADR-006, asynchronous). The route lives in the orchestrator — not the
intake feature — because it deliberately spans several features; intake stays a pure
feature exposing only its use-case + schemas.

The request/response contract is unchanged from FR-03 (still ``PasteRequest`` →
``PasteResponse``, still 201) — only the timing changed: the pipeline no longer runs
inside the request, so the response no longer waits on the slow LLM/web calls. The
background task persists the final status (``"ready"`` / ``"failed"``); the UI reflects
it on any load and live-updates by polling. The empty-body :class:`ValidationError`
from the intake domain rule is still translated to 422 by the handler in ``app.main``.

The re-analyze endpoint schedules the same background pipeline; ``/research`` stays a
synchronous, explicit action and keeps injecting the LLM + web seams via ``Depends`` so
tests override them at the composition seams and never touch the network.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    get_llm_provider,
    get_web_research,
    make_conversation_repository,
    make_ingest_paste,
    make_run_research,
    resolve_optional_override,
)
from features.intake.adapters.inbound.http.schemas import PasteRequest, PasteResponse
from features.research.application.ports.outbound import WebResearchPort
from orchestrator.adapters.inbound.http.schemas import (
    AnalyzeResponse,
    AnalyzeStartedResponse,
    ModelOverrideRequest,
)
from orchestrator.background import STATUS_ANALYZING, schedule_pipeline
from shared.db.engine import get_session
from shared.llm.port import LLMProvider

router = APIRouter(tags=["intake"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]
WebDep = Annotated[WebResearchPort, Depends(get_web_research)]


@router.post("/messages", response_model=PasteResponse, status_code=status.HTTP_201_CREATED)
async def post_message(
    body: PasteRequest,
    session: SessionDep,
) -> PasteResponse:
    """Ingest a pasted recruiter message (FR-03) and SCHEDULE the pipeline (ADR-006).

    A manual paste is trusted, so it SKIPS the FR-04 relevance gate. Intake persists
    the conversation + verbatim message; the route then marks it ``"analyzing"`` and
    fires the extract → research → draft pipeline on a background task, returning the
    conversation id at once (the request no longer blocks on the AI calls). The
    background task persists the final ``analysis_status``; the captured conversation +
    message are never lost (NFR-04).
    """
    conversation_id = await make_ingest_paste(session).execute(
        body=body.body,
        channel=body.source,
        sender_name=body.sender_name,
        sender_email=body.sender_email,
        job_url=body.job_url,
        message_date=body.message_date,
    )
    # Persist "analyzing" in THIS request's transaction so any page load between now
    # and the background task finishing already reflects the in-flight status.
    await make_conversation_repository(session).set_analysis_status(
        conversation_id, STATUS_ANALYZING
    )
    schedule_pipeline(conversation_id)
    return PasteResponse(conversation_id=conversation_id)


@router.post(
    "/conversations/{conversation_id}/analyze",
    response_model=AnalyzeStartedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_conversation(
    conversation_id: UUID,
    session: SessionDep,
    body: ModelOverrideRequest | None = None,
) -> AnalyzeStartedResponse:
    """SCHEDULE a (re)analysis pass on a conversation (ADR-006, asynchronous).

    Powers the "(re)run analysis" UI affordance: the user re-runs an already-captured
    conversation — e.g. after fixing the profile, or for a thread added by hand. Like
    ``POST /messages``, it now marks the conversation ``"analyzing"`` and fires the
    extract → research → draft pipeline on a BACKGROUND task, returning 202 immediately
    instead of blocking on the AI calls. The pipeline still degrades gracefully
    (NFR-04) and the conversation is never rolled back; the background task persists the
    final ``analysis_status``, which the UI polls for. Returns the conversation id and
    the new status (``"analyzing"``)."""
    await make_conversation_repository(session).set_analysis_status(
        conversation_id, STATUS_ANALYZING
    )
    schedule_pipeline(
        conversation_id,
        provider=body.provider if body else None,
        model=body.model if body else None,
    )
    return AnalyzeStartedResponse(
        conversation_id=conversation_id, status=STATUS_ANALYZING
    )


@router.post(
    "/conversations/{conversation_id}/research",
    response_model=AnalyzeResponse,
)
async def research_conversation(
    conversation_id: UUID,
    session: SessionDep,
    llm: LLMDep,
    web: WebDep,
    body: ModelOverrideRequest | None = None,
) -> AnalyzeResponse:
    """Run company research on demand (FR-06) — the separate "Research company" click.

    The Gmail import consolidates + extracts only; company analysis is a deliberate,
    separate action the user triggers afterward (ADR-014). This reuses the
    conversation's existing extraction (no re-extract, no draft) and runs research. A
    422 (via the ``ValidationError`` handler) is returned when there is nothing to
    research yet (not analyzed / no company). An optional ``(provider, model)`` runs the
    research on an ad-hoc model override (FR-14) instead of the configured default."""
    override = await resolve_optional_override(
        session, body.provider if body else None, body.model if body else None
    )
    run_research = await make_run_research(session, llm, web, override=override)
    brief = await run_research.execute(conversation_id=conversation_id)
    return AnalyzeResponse(
        conversation_id=conversation_id,
        has_extraction=True,
        has_brief=brief is not None,
        has_draft=False,
        errors=[],
    )
