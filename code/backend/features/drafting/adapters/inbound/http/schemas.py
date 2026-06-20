"""Pydantic v2 response model for the FR-07 draft API.

HTTP boundary DTO — it never leaks into the domain or application layers. It
exposes the full persisted draft, including the ``edited_body`` / ``edited_by_user``
revision fields (kept for the draft-review surface in a later increment) and the
``tone`` enum, which serializes to its string value (e.g. ``"warm_professional"``).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from shared.db.enums import DraftTone


class DraftResponse(BaseModel):
    """The persisted reply draft for a conversation (FR-07)."""

    id: UUID
    conversation_id: UUID
    body: str
    tone: DraftTone
    length_target: int
    included_points: list[str] = Field(default_factory=list)
    edited_body: str | None = None
    edited_by_user: bool = False
    is_current: bool = True
    generated_at: datetime | None = None


class DraftEditRequest(BaseModel):
    """``PATCH /conversations/{id}/draft`` body (FR-15 draft edit).

    The user's inline revision of the current draft; stored as ``edited_body`` with
    ``edited_by_user=True`` while the original generated ``body`` is preserved.
    """

    edited_body: str


class DraftRegenerateRequest(BaseModel):
    """``POST /conversations/{id}/draft/regenerate`` body (FR-07 regenerate).

    ``tone`` defaults to the FR-07 default register and ``length_target`` to the FR-07
    default word count, so a bare ``{}`` regenerates in the warm-professional tone. The
    optional ``provider`` / ``model`` (FR-14) regenerate on an ad-hoc model override —
    the "regenerate with model X" dropdown — when BOTH are present; otherwise the
    configured default model is used.
    """

    tone: DraftTone = DraftTone.warm_professional
    length_target: int = 150
    provider: str | None = None
    model: str | None = None
