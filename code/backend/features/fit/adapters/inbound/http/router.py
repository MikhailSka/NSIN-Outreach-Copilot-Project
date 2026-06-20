"""HTTP router for the FR-08 flags API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves the repository / use-case
from the composition root (passing the request-scoped ``AsyncSession`` from
``get_session``), and maps the domain :class:`Flag` to a response DTO. Flags are
advisory, so listing an empty conversation returns ``[]`` (a 200, never a 404);
``NotFoundError`` → 404 (raised by ``UpdateFlag`` for an unknown id) is translated
by the handler registered in ``app.main``.

Computing flags is driven by the orchestrator after extraction (ADR-006), not
from HTTP here; this router exposes read + the user's dismiss/note update only.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import make_add_flag, make_flag_repository, make_update_flag
from features.fit.adapters.inbound.http.schemas import (
    AddFlagRequest,
    FlagPatchRequest,
    FlagResponse,
)
from features.fit.domain.models import Flag
from shared.db.engine import get_session

router = APIRouter(tags=["fit"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _flag_response(flag: Flag) -> FlagResponse:
    assert flag.id is not None  # set by the repository on persist
    return FlagResponse(
        id=flag.id,
        conversation_id=flag.conversation_id,
        type=flag.type,
        target=flag.target,
        message=flag.message,
        severity=flag.severity,
        verdict=flag.verdict,
        user_note=flag.user_note,
        dismissed=flag.dismissed,
        created_at=flag.created_at,
    )


@router.get(
    "/conversations/{conversation_id}/flags",
    response_model=list[FlagResponse],
)
async def get_flags(
    conversation_id: UUID,
    session: SessionDep,
) -> list[FlagResponse]:
    """Return the conversation's advisory flags (an empty list when none)."""
    flags = await make_flag_repository(session).list_by_conversation(conversation_id)
    return [_flag_response(flag) for flag in flags]


@router.post(
    "/conversations/{conversation_id}/flags",
    response_model=FlagResponse,
)
async def add_flag(
    conversation_id: UUID,
    body: AddFlagRequest,
    session: SessionDep,
) -> FlagResponse:
    """Append a user-authored advisory flag to the conversation (FR-08).

    The flag is inserted alongside any pipeline-computed flags (a single insert,
    never the wholesale recompute). Flags are advisory, so this neither rejects nor
    filters the conversation."""
    flag = await make_add_flag(session).execute(
        conversation_id=conversation_id,
        type=body.type,
        target=body.target,
        message=body.message,
        severity=body.severity,
        verdict=body.verdict,
    )
    return _flag_response(flag)


@router.patch("/flags/{flag_id}", response_model=FlagResponse)
async def patch_flag(
    flag_id: UUID,
    body: FlagPatchRequest,
    session: SessionDep,
) -> FlagResponse:
    """Apply the user's dismiss/note update (only the provided fields). 404 when
    no flag has that id."""
    # exclude_unset → only the keys the client actually sent are forwarded, so an
    # omitted field is left untouched while an explicit ``user_note: null`` clears it.
    fields = body.model_dump(exclude_unset=True)
    flag = await make_update_flag(session).execute(flag_id=flag_id, **fields)
    return _flag_response(flag)
