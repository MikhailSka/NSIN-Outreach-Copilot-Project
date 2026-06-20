"""Pydantic v2 request/response models for the FR-05 extraction API.

HTTP boundary DTOs — they never leak into the domain or application layers. Enum
fields serialize to their string values (e.g. ``"senior"``) because the shared
enums are :class:`enum.StrEnum`.

``ExtractionPatchRequest`` makes **every** field optional so a client sends only
what it wants to change; the router applies just the explicitly-set keys
(``model_dump(exclude_unset=True)``), which is what turns this into a partial
update that preserves untouched fields.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from shared.db.enums import EmploymentType, OutreachIntent, RemoteMode, Seniority


class ExtractionResponse(BaseModel):
    """The persisted structured extraction for a conversation (FR-05)."""

    id: UUID
    conversation_id: UUID
    source_message_id: UUID | None = None
    hiring_company: str | None = None
    recruiter_company: str | None = None
    is_via_agency: bool = False
    role_title: str | None = None
    recruiter_name: str | None = None
    seniority: Seniority | None = None
    employment_type: EmploymentType | None = None
    location: str | None = None
    remote: RemoteMode | None = None
    compensation: str | None = None
    tech_stack: list[str] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    job_url: str | None = None
    intent: OutreachIntent | None = None
    summary: str
    confidence: dict[str, float] = Field(default_factory=dict)
    edited_by_user: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ExtractionPatchRequest(BaseModel):
    """``PATCH /conversations/{id}/extraction`` body — all fields optional.

    Only the keys explicitly present are applied (the router uses
    ``exclude_unset``); the edit marks the extraction ``edited_by_user = True``.
    """

    hiring_company: str | None = None
    recruiter_company: str | None = None
    is_via_agency: bool | None = None
    role_title: str | None = None
    recruiter_name: str | None = None
    seniority: Seniority | None = None
    employment_type: EmploymentType | None = None
    location: str | None = None
    remote: RemoteMode | None = None
    compensation: str | None = None
    tech_stack: list[str] | None = None
    key_points: list[str] | None = None
    job_url: str | None = None
    intent: OutreachIntent | None = None
    summary: str | None = Field(default=None, max_length=280)
    confidence: dict[str, float] | None = None
