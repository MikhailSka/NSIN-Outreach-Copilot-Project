"""Pydantic v2 request/response models for the FR-01 profile & goals API.

These are the HTTP boundary DTOs — they never leak into the domain or application
layers. Field defaults mirror the ``Goals`` domain dataclass so an empty PUT /goals
body is valid (FR-01 allows empty target_roles).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GoalsRequest(BaseModel):
    """PUT /goals body. All fields optional; empty target_roles is allowed."""

    target_roles: list[str] = Field(default_factory=list)
    avoid_roles: list[str] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    allow_strategic_exceptions: bool = True
    notes: str | None = None


class GoalsResponse(BaseModel):
    """Current goals as returned by PUT /goals and GET /goals."""

    target_roles: list[str] = Field(default_factory=list)
    avoid_roles: list[str] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    deal_breakers: list[str] = Field(default_factory=list)
    allow_strategic_exceptions: bool = True
    notes: str | None = None
    id: UUID | None = None
    updated_at: datetime | None = None


class DocumentResponse(BaseModel):
    """One uploaded grounding document's metadata (RW-3).

    ``raw_text`` is never returned — it is summarised by ``text_length``. ``doc_type``
    is one of ``cv`` / ``cover_letter`` / ``other``; every active document feeds the
    AI grounding.
    """

    id: UUID
    filename: str
    doc_type: str
    format: str
    text_length: int
    is_active: bool
    parsed_at: datetime | None = None
