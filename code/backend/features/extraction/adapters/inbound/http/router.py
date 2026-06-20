"""HTTP router for the FR-05 extraction API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves the repository / use-case
from the composition root (passing the request-scoped ``AsyncSession`` from
``get_session``), and maps the domain ``Extraction`` to a response DTO.
Domain/boundary errors (``ValidationError`` → 422, ``NotFoundError`` → 404) are
raised and translated by the handlers registered in ``app.main`` — the router
stays free of HTTP status plumbing.

This increment exposes read + user-edit only:
- ``GET /conversations/{id}/extraction`` → the persisted extraction or 404.
- ``PATCH /conversations/{id}/extraction`` → apply a partial user edit.
Running the LLM extraction (``ExtractOpportunity``) is wired by the orchestrator
in a later increment, not from HTTP here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_edit_extraction, make_extraction_repository
from features.extraction.adapters.inbound.http.schemas import (
    ExtractionPatchRequest,
    ExtractionResponse,
)
from features.extraction.domain.models import Extraction
from shared.db.engine import get_session
from shared.errors import NotFoundError

router = APIRouter(tags=["extraction"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _extraction_response(extraction: Extraction) -> ExtractionResponse:
    assert extraction.id is not None  # set by the repository on persist
    return ExtractionResponse(
        id=extraction.id,
        conversation_id=extraction.conversation_id,
        source_message_id=extraction.source_message_id,
        hiring_company=extraction.hiring_company,
        recruiter_company=extraction.recruiter_company,
        is_via_agency=extraction.is_via_agency,
        role_title=extraction.role_title,
        recruiter_name=extraction.recruiter_name,
        seniority=extraction.seniority,
        employment_type=extraction.employment_type,
        location=extraction.location,
        remote=extraction.remote,
        compensation=extraction.compensation,
        tech_stack=list(extraction.tech_stack),
        key_points=list(extraction.key_points),
        job_url=extraction.job_url,
        intent=extraction.intent,
        summary=extraction.summary,
        confidence=dict(extraction.confidence),
        edited_by_user=extraction.edited_by_user,
        created_at=extraction.created_at,
        updated_at=extraction.updated_at,
    )


@router.get(
    "/conversations/{conversation_id}/extraction",
    response_model=ExtractionResponse,
)
async def get_extraction(
    conversation_id: UUID,
    session: SessionDep,
) -> ExtractionResponse:
    """Return the conversation's structured extraction, or 404 if none exists."""
    extraction = await make_extraction_repository(session).get_by_conversation(
        conversation_id
    )
    if extraction is None:
        raise NotFoundError(
            f"No extraction exists for conversation {conversation_id}"
        )
    return _extraction_response(extraction)


@router.patch(
    "/conversations/{conversation_id}/extraction",
    response_model=ExtractionResponse,
)
async def patch_extraction(
    conversation_id: UUID,
    body: ExtractionPatchRequest,
    session: SessionDep,
) -> ExtractionResponse:
    """Apply a partial user edit (only the provided fields) and mark it
    ``edited_by_user``. 404 when the conversation has no extraction yet."""
    # exclude_unset → only the keys the client actually sent are applied, so
    # untouched fields are preserved (true partial update).
    fields = body.model_dump(exclude_unset=True)
    extraction = await make_edit_extraction(session).execute(
        conversation_id=conversation_id, **fields
    )
    return _extraction_response(extraction)
