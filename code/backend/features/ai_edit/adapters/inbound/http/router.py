"""HTTP router for the FR-19 ai_edit action (ADR-003 inbound adapter / ADR-015 action).

Two thin transport endpoints over an EXISTING conversation:

- ``POST /conversations/{id}/ai-edit`` — propose. Runs ``ProposeAiEdit`` and returns
  the structured patch, or a refusal with a reason. Persists NOTHING. 404 if the
  conversation is missing.
- ``POST /conversations/{id}/ai-edit/apply`` — apply. Runs ``ApplyAiEdit`` over the
  CONFIRMED patch and persists it through the existing tracker/research write paths.
  404 if missing; 422 (via the ``ValidationError`` handler) when the patch is
  malformed or targets an off-limits field.

The LLM provider is injected via ``Depends(get_llm_provider)`` (the runtime-resolved
provider, FR-14) so the integration tests override it with ``FakeLLM`` at that seam and
never touch a live model. Domain/boundary errors (``ValidationError`` → 422,
``NotFoundError`` → 404) are raised and translated by the handlers in ``app.main`` —
the router stays free of HTTP status plumbing. These routes live alongside the other
cross-feature conversation routes (the pipeline router owns analyze/research) because
``ai_edit`` deliberately spans features; the ai_edit feature only exposes its use-cases.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    get_llm_provider,
    make_apply_ai_edit,
    make_propose_ai_edit,
)
from features.ai_edit.adapters.inbound.http.schemas import (
    AiEditRequest,
    AiEditResponse,
    ApplyAiEditRequest,
    PatchOpModel,
)
from features.ai_edit.domain.models import AiEditResult, PatchOp
from shared.db.engine import get_session
from shared.llm.port import LLMProvider

router = APIRouter(tags=["ai-edit"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]


def _op_model(op: PatchOp) -> PatchOpModel:
    return PatchOpModel(
        target=op.target,
        op=op.op,
        after=op.after,
        field=op.field,
        before=op.before,
    )


def _response(result: AiEditResult) -> AiEditResponse:
    return AiEditResponse(
        grounded=result.grounded,
        refusal_reason=result.refusal_reason,
        proposed_patch=[_op_model(op) for op in result.proposed_patch],
    )


def _to_domain(op: PatchOpModel) -> PatchOp:
    return PatchOp(
        target=op.target,
        op=op.op,
        after=op.after,
        field=op.field,
        before=op.before,
    )


@router.post(
    "/conversations/{conversation_id}/ai-edit",
    response_model=AiEditResponse,
)
async def propose_ai_edit(
    conversation_id: UUID,
    body: AiEditRequest,
    session: SessionDep,
    llm: LLMDep,
) -> AiEditResponse:
    """Propose an AI edit over a conversation (FR-19) — preview only, persists nothing.

    Returns a structured ``proposed_patch`` (before/after) for the user to confirm, or
    ``grounded=false`` + a reason when the instruction is out of scope / ungrounded /
    off-limits (NFR-06). A provider failure degrades to a refusal, not a 500. 404 when
    the conversation does not exist."""
    propose = await make_propose_ai_edit(session, llm)
    result = await propose.execute(
        conversation_id=conversation_id,
        instruction=body.instruction,
        context=body.context,
    )
    return _response(result)


@router.post(
    "/conversations/{conversation_id}/ai-edit/apply",
    response_model=AiEditResponse,
)
async def apply_ai_edit(
    conversation_id: UUID,
    body: ApplyAiEditRequest,
    session: SessionDep,
) -> AiEditResponse:
    """Apply a CONFIRMED AI-edit patch (FR-19) and persist it.

    Routes each op to the existing tracker/research write paths (brief edit / note /
    appended message / scalar field). 404 when the conversation does not exist; 422
    when the patch is empty, malformed, or targets an off-limits field. No LLM call —
    this just replays the already-previewed change."""
    patch = [_to_domain(op) for op in body.operations()]
    result = await make_apply_ai_edit(session).execute(
        conversation_id=conversation_id, patch=patch
    )
    return _response(result)
