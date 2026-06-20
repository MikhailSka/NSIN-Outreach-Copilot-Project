"""Pydantic v2 request/response models for the FR-06 research brief API.

HTTP boundary DTOs — they never leak into the domain or application layers.
``sources`` serialize as a list of ``{title, url}`` objects, mirroring the JSONB
shape the brief is stored as and the ``{title, url}`` contract in FR-06.

``BriefPatchRequest`` makes the editable fields optional so a client sends only
what it wants to change; the router applies just the explicitly-set keys
(``model_dump(exclude_unset=True)``), preserving untouched fields and the cited
sources (SET-1 editable brief).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class SourceResponse(BaseModel):
    """A single cited reference for a brief claim (FR-06 ``sources``)."""

    title: str
    url: str


class BriefResponse(BaseModel):
    """The persisted company + position research brief for a conversation (FR-06)."""

    id: UUID
    conversation_id: UUID
    researched_company: str
    company_summary: str | None = None
    company_size: str | None = None
    news: list[str] = Field(default_factory=list)
    sources: list[SourceResponse] = Field(default_factory=list)
    position_source_url: str | None = None
    position_requirements: list[str] = Field(default_factory=list)
    position_responsibilities: list[str] = Field(default_factory=list)
    relevance_notes: str | None = None
    fit_flags: list[str] = Field(default_factory=list)
    generated_at: datetime | None = None


class BriefPatchRequest(BaseModel):
    """``PATCH /conversations/{id}/brief`` body — all editable fields optional.

    Only the keys explicitly present are applied (the router uses
    ``exclude_unset``). Identity, the researched company, cited sources, the
    position source URL and AI fit_flags are intentionally not editable here.
    """

    company_summary: str | None = None
    company_size: str | None = None
    news: list[str] | None = None
    position_requirements: list[str] | None = None
    position_responsibilities: list[str] | None = None
    relevance_notes: str | None = None
