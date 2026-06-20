"""Pydantic v2 request/response models for the FR-08 flags API.

HTTP boundary DTOs — they never leak into the domain or application layers. Enum
fields serialize to their string values because the shared enums are
:class:`enum.StrEnum`.

``FlagPatchRequest`` makes both fields optional so a client sends only what it
wants to change; the router applies just the explicitly-set keys
(``model_dump(exclude_unset=True)``), which keeps ``user_note: null`` (clear the
note) distinct from "field omitted" (leave it untouched).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from shared.db.enums import FlagSeverity, FlagType, FlagVerdict


class AddFlagRequest(BaseModel):
    """``POST /conversations/{id}/flags`` body — a user-authored advisory flag.

    ``type`` says what kind of highlight it is; ``target`` names the thing it is
    about and ``message`` is the human-readable note. ``severity`` defaults to
    ``info`` and ``verdict`` is only meaningful for ``goal_fit`` flags (left
    ``None`` otherwise). The flag is appended alongside any pipeline-computed flags.
    """

    type: FlagType
    target: str = Field(min_length=1)
    message: str = Field(min_length=1)
    severity: FlagSeverity = FlagSeverity.info
    verdict: FlagVerdict | None = None


class FlagResponse(BaseModel):
    """One persisted advisory flag for a conversation (FR-08)."""

    id: UUID
    conversation_id: UUID
    type: FlagType
    target: str
    message: str
    severity: FlagSeverity
    verdict: FlagVerdict | None = None
    user_note: str | None = None
    dismissed: bool = False
    created_at: datetime | None = None


class FlagPatchRequest(BaseModel):
    """``PATCH /flags/{flag_id}`` body — both fields optional (partial update)."""

    dismissed: bool | None = None
    user_note: str | None = None
