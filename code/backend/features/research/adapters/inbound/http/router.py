"""HTTP router for the FR-06 research brief API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves the repository from the
composition root (passing the request-scoped ``AsyncSession`` from
``get_session``), and maps the domain ``Brief`` to a response DTO. A missing
brief is raised as ``NotFoundError`` → 404 by the handler registered in
``app.main`` — the router stays free of HTTP status plumbing.

This adapter exposes read + user-edit access:
- ``GET /conversations/{id}/brief`` → the persisted brief or 404.
- ``PATCH /conversations/{id}/brief`` → apply a partial user edit (SET-1).
Running the research pipeline (``BuildBrief``) is wired by the orchestrator, not
from HTTP here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_edit_brief, make_research_brief_repository
from features.research.adapters.inbound.http.schemas import (
    BriefPatchRequest,
    BriefResponse,
    SourceResponse,
)
from features.research.domain.models import Brief
from shared.db.engine import get_session
from shared.errors import NotFoundError

router = APIRouter(tags=["research"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _brief_response(brief: Brief) -> BriefResponse:
    assert brief.id is not None  # set by the repository on persist
    return BriefResponse(
        id=brief.id,
        conversation_id=brief.conversation_id,
        researched_company=brief.researched_company,
        company_summary=brief.company_summary,
        company_size=brief.company_size,
        news=list(brief.news),
        sources=[SourceResponse(title=s.title, url=s.url) for s in brief.sources],
        position_source_url=brief.position_source_url,
        position_requirements=list(brief.position_requirements),
        position_responsibilities=list(brief.position_responsibilities),
        relevance_notes=brief.relevance_notes,
        fit_flags=list(brief.fit_flags),
        generated_at=brief.generated_at,
    )


@router.get(
    "/conversations/{conversation_id}/brief",
    response_model=BriefResponse,
)
async def get_brief(
    conversation_id: UUID,
    session: SessionDep,
) -> BriefResponse:
    """Return the conversation's research brief, or 404 if none exists."""
    brief = await make_research_brief_repository(session).get_by_conversation(
        conversation_id
    )
    if brief is None:
        raise NotFoundError(
            f"No research brief exists for conversation {conversation_id}"
        )
    return _brief_response(brief)


@router.patch(
    "/conversations/{conversation_id}/brief",
    response_model=BriefResponse,
)
async def patch_brief(
    conversation_id: UUID,
    body: BriefPatchRequest,
    session: SessionDep,
) -> BriefResponse:
    """Apply a partial user edit to the brief (only the provided fields).

    404 when the conversation has no brief yet. ``exclude_unset`` → only the keys
    the client actually sent are applied, so untouched fields (and the cited
    sources) are preserved (true partial update)."""
    fields = body.model_dump(exclude_unset=True)
    brief = await make_edit_brief(session).execute(
        conversation_id=conversation_id, **fields
    )
    return _brief_response(brief)
