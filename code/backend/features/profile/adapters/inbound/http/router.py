"""HTTP router for the FR-01 / RW-3 documents & goals API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves use-cases from the composition
root (passing the request-scoped ``AsyncSession`` from ``get_session``), and maps
domain objects to response DTOs. Domain/boundary errors (``ValidationError`` →422,
``NotFoundError`` →404) are raised and translated by the handlers registered in
``app.main`` — the router stays free of HTTP status plumbing.

RW-3: the single active profile is replaced by MULTIPLE uploaded grounding
documents (CV, cover letter, others). ``/documents`` adds/lists/deletes them; every
active document feeds the AI grounding.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    make_add_document,
    make_delete_document,
    make_goals_repository,
    make_list_documents,
    make_save_goals,
)
from features.profile.adapters.inbound.http.schemas import (
    DocumentResponse,
    GoalsRequest,
    GoalsResponse,
)
from features.profile.application.use_cases.add_document import AddDocument
from features.profile.application.use_cases.delete_document import DeleteDocument
from features.profile.application.use_cases.list_documents import ListDocuments
from features.profile.application.use_cases.save_goals import SaveGoals
from features.profile.domain.models import Goals, Profile
from features.profile.domain.rules import infer_format_from_filename, parse_doc_type
from shared.db.engine import get_session

router = APIRouter(tags=["profile"])

# Annotated dependency aliases keep the route signatures clean and avoid B008
# (no function calls in argument defaults) while staying the FastAPI idiom.
SessionDep = Annotated[AsyncSession, Depends(get_session)]
UploadFileDep = Annotated[UploadFile, File(...)]
DocTypeDep = Annotated[str, Form()]


def _document_response(document: Profile) -> DocumentResponse:
    assert document.id is not None  # set by the repository on persist
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        doc_type=document.doc_type.value,
        format=document.fmt.value,
        text_length=len(document.raw_text),
        is_active=document.is_active,
        parsed_at=document.parsed_at,
    )


def _goals_response(goals: Goals) -> GoalsResponse:
    return GoalsResponse(
        target_roles=goals.target_roles,
        avoid_roles=goals.avoid_roles,
        priorities=goals.priorities,
        deal_breakers=goals.deal_breakers,
        allow_strategic_exceptions=goals.allow_strategic_exceptions,
        notes=goals.notes,
        id=goals.id,
        updated_at=goals.updated_at,
    )


@router.post("/documents", response_model=DocumentResponse)
async def add_document(
    file: UploadFileDep,
    session: SessionDep,
    doc_type: DocTypeDep = "cv",
) -> DocumentResponse:
    """Upload a grounding document (CV / cover letter / other); it is stored active."""
    fmt = infer_format_from_filename(file.filename or "")
    parsed_doc_type = parse_doc_type(doc_type)
    content = await file.read()
    use_case: AddDocument = make_add_document(session)
    document = await use_case.execute(
        filename=file.filename or "",
        fmt=fmt,
        content=content,
        doc_type=parsed_doc_type,
    )
    return _document_response(document)


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    session: SessionDep,
) -> list[DocumentResponse]:
    """Return every uploaded grounding document (newest first)."""
    use_case: ListDocuments = make_list_documents(session)
    documents = await use_case.execute()
    return [_document_response(d) for d in documents]


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    session: SessionDep,
) -> Response:
    """Delete one grounding document; 404 if it does not exist."""
    use_case: DeleteDocument = make_delete_document(session)
    await use_case.execute(document_id)
    return Response(status_code=204)


@router.put("/goals", response_model=GoalsResponse)
async def put_goals(
    body: GoalsRequest,
    session: SessionDep,
) -> GoalsResponse:
    """Create or update the goals singleton (FR-01); empty target_roles allowed."""
    use_case: SaveGoals = make_save_goals(session)
    goals = await use_case.execute(
        target_roles=body.target_roles,
        avoid_roles=body.avoid_roles,
        priorities=body.priorities,
        deal_breakers=body.deal_breakers,
        allow_strategic_exceptions=body.allow_strategic_exceptions,
        notes=body.notes,
    )
    return _goals_response(goals)


@router.get("/goals", response_model=GoalsResponse)
async def get_goals(
    session: SessionDep,
) -> GoalsResponse:
    """Return the current goals, or empty defaults (200) when none are set yet."""
    goals = await make_goals_repository(session).get()
    if goals is None:
        return GoalsResponse()
    return _goals_response(goals)
