"""Pydantic v2 contract for the LLM's extraction output (FR-05 / NFR-06).

This is the **only** Pydantic model in the extraction application layer, and it
exists deliberately: the LLM is an external, untrusted system, so its raw JSON is
validated here before it is ever mapped to the domain ``Extraction``. That makes
this schema the NFR-06 boundary — "100% of stored extractions schema-valid". The
domain dataclass stays plain; this DTO never leaks past the use-case.

Field set = the domain model MINUS the fields the LLM must not (and cannot)
supply: ``conversation_id`` / ``source_message_id`` (caller-supplied),
``id`` / ``created_at`` / ``updated_at`` (server-assigned), and ``edited_by_user``
(a user-action flag, always False on a fresh extraction).

**Tolerance vs. fabrication (NFR-06).** Real models — especially small local ones
— return *almost* schema-valid JSON: a capitalised enum (``"Senior"``), an
off-vocabulary value (``"permanent"``), a list given as a comma string, or a
slightly long summary. The validators below coerce what they safely can and
degrade an unrecognised value to ``None``/empty rather than rejecting the whole
extraction. That is the correct NFR-06 reading: never *invent* a value, but don't
discard a good extraction over one field the model phrased differently.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from shared.db.enums import EmploymentType, OutreachIntent, RemoteMode, Seniority

_ENUM_BY_FIELD: dict[str, type[StrEnum]] = {
    "seniority": Seniority,
    "employment_type": EmploymentType,
    "remote": RemoteMode,
    "intent": OutreachIntent,
}


class ExtractionPayload(BaseModel):
    """Schema-validated LLM output for a single opportunity extraction (FR-05)."""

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
    summary: str = Field(default="", max_length=280)
    confidence: dict[str, float] = Field(default_factory=dict)

    @field_validator("seniority", "employment_type", "remote", "intent", mode="before")
    @classmethod
    def _coerce_enum(cls, value: Any, info: Any) -> Any:
        # Map a case-insensitive string to the enum value; an unrecognised label
        # becomes None (degrade, don't fabricate or hard-fail). Pass through None
        # and already-typed enum members untouched.
        if value is None or isinstance(
            value, Seniority | EmploymentType | RemoteMode | OutreachIntent
        ):
            return value
        if isinstance(value, str):
            key = value.strip().lower()
            allowed = {member.value for member in _ENUM_BY_FIELD[info.field_name]}
            return key if key in allowed else None
        return None

    @field_validator("tech_stack", "key_points", mode="before")
    @classmethod
    def _coerce_str_list(cls, value: Any) -> list[str]:
        # Accept a real list, a comma/newline-separated string, or junk → [].
        if value is None:
            return []
        if isinstance(value, str):
            parts = value.replace("\n", ",").split(",")
            return [p.strip() for p in parts if p.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @field_validator("confidence", mode="before")
    @classmethod
    def _coerce_confidence(cls, value: Any) -> dict[str, float]:
        # Keep only entries whose value is numeric; anything else → {}.
        if not isinstance(value, dict):
            return {}
        out: dict[str, float] = {}
        for key, raw in value.items():
            try:
                out[str(key)] = float(raw)
            except (TypeError, ValueError):
                continue
        return out

    @field_validator("summary", mode="before")
    @classmethod
    def _coerce_summary(cls, value: Any) -> str:
        # Summary is for the list view; a missing one is acceptable (empty), and an
        # over-long one is truncated to the 280-char bound rather than rejected.
        if value is None:
            return ""
        return str(value).strip()[:280]
