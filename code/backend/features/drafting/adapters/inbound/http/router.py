"""HTTP router for the FR-07 draft API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves the repository / use-case from
the composition root (passing the request-scoped ``AsyncSession`` from
``get_session``), and maps the domain ``Draft`` to a response DTO. A missing draft
is raised as ``NotFoundError`` → 404 by the handler registered in ``app.main`` —
the router stays free of HTTP status plumbing.

Endpoints:
- ``GET /conversations/{id}/draft`` — the current draft (404 if none).
- ``PATCH /conversations/{id}/draft`` — store the user's inline edit (FR-15).
- ``POST /conversations/{id}/draft/regenerate`` — re-draft in a new tone (FR-07);
  the LLM provider is injected at the ``get_llm_provider`` seam so tests can script
  it, and a missing active profile surfaces as ``ValidationError`` → 422.

Generating the *first* draft (``GenerateDraft``) is driven by the per-message
pipeline (ADR-006), not from HTTP here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    get_llm_provider,
    make_draft_repository,
    make_edit_draft,
    make_regenerate_draft_flow,
    resolve_optional_override,
)
from features.drafting.adapters.inbound.http.schemas import (
    DraftEditRequest,
    DraftRegenerateRequest,
    DraftResponse,
)
from features.drafting.domain.models import Draft
from shared.db.engine import get_session
from shared.errors import NotFoundError
from shared.llm.port import LLMProvider

router = APIRouter(tags=["drafting"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]


def _draft_response(draft: Draft) -> DraftResponse:
    assert draft.id is not None  # set by the repository on persist
    return DraftResponse(
        id=draft.id,
        conversation_id=draft.conversation_id,
        body=draft.body,
        tone=draft.tone,
        length_target=draft.length_target,
        included_points=list(draft.included_points),
        edited_body=draft.edited_body,
        edited_by_user=draft.edited_by_user,
        is_current=draft.is_current,
        generated_at=draft.generated_at,
    )


@router.get(
    "/conversations/{conversation_id}/draft",
    response_model=DraftResponse,
)
async def get_draft(
    conversation_id: UUID,
    session: SessionDep,
) -> DraftResponse:
    """Return the conversation's current reply draft, or 404 if none exists."""
    draft = await make_draft_repository(session).get_current(conversation_id)
    if draft is None:
        raise NotFoundError(f"No draft exists for conversation {conversation_id}")
    return _draft_response(draft)


@router.patch(
    "/conversations/{conversation_id}/draft",
    response_model=DraftResponse,
)
async def edit_draft(
    conversation_id: UUID,
    body: DraftEditRequest,
    session: SessionDep,
) -> DraftResponse:
    """Store the user's inline edit of the current draft (FR-15).

    The revision is kept in ``edited_body`` with ``edited_by_user=true`` while the
    original generated body is preserved. 404 when the conversation has no draft."""
    draft = await make_edit_draft(session).execute(
        conversation_id=conversation_id, edited_body=body.edited_body
    )
    return _draft_response(draft)


@router.post(
    "/conversations/{conversation_id}/draft/regenerate",
    response_model=DraftResponse,
)
async def regenerate_draft(
    conversation_id: UUID,
    body: DraftRegenerateRequest,
    session: SessionDep,
    llm: LLMDep,
) -> DraftResponse:
    """Re-draft the reply in a new tone / length (FR-07; used by the FR-15 UI).

    Demotes the prior current draft and persists the new one. 422 when there is no
    active profile to ground the draft (``GenerateDraft`` guards this). An optional
    ``(provider, model)`` regenerates on an ad-hoc model override (FR-14) instead of the
    configured default."""
    override = await resolve_optional_override(session, body.provider, body.model)
    flow = await make_regenerate_draft_flow(session, llm, override=override)
    draft = await flow.execute(
        conversation_id=conversation_id,
        tone=body.tone,
        length_target=body.length_target,
    )
    return _draft_response(draft)
