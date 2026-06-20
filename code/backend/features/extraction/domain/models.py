"""Domain model for the extraction feature (FR-05).

PURE domain layer (ADR-003 hexagonal boundary): a frozen dataclass with **no**
SQLAlchemy, FastAPI, or Pydantic imports. The only permitted import is
``shared.db.enums`` — plain :class:`enum.StrEnum` value objects, not persistence.

This is the assistant's current structured understanding of one conversation
(1:1 with a conversation). It holds whatever the LLM could extract; absent
information stays ``None`` / empty — the model **never fabricates** (NFR-06).

Why server-managed fields are ``| None`` with a default: ``id`` and the
timestamps are assigned by PostgreSQL. A caller constructs an instance *without*
them; the repository persists it and returns a **new** frozen instance with those
fields populated from the row. Mutate via :func:`dataclasses.replace` — the domain
stays immutable. Mutable defaults (``tech_stack``/``key_points``/``confidence``)
use ``field(default_factory=...)`` so instances never share a list/dict.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from shared.db.enums import EmploymentType, OutreachIntent, RemoteMode, Seniority


@dataclass(frozen=True, slots=True)
class Extraction:
    """AI-extracted structured opportunity data (FR-05); user-editable, never fabricated.

    ``hiring_company`` is the real employer/client and ``recruiter_company`` is the
    agency/sender — extraction keeps them distinct because recruiters often write
    "on behalf of our client" (``is_via_agency=True``), feeding research (FR-06).
    ``confidence`` is a per-field 0–1 map used by FR-08 highlighting;
    ``edited_by_user`` records that a manual correction overrode the AI value and
    guards re-extraction.
    """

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
    tech_stack: list[str] = field(default_factory=list)
    key_points: list[str] = field(default_factory=list)
    job_url: str | None = None
    intent: OutreachIntent | None = None
    summary: str = ""
    confidence: dict[str, float] = field(default_factory=dict)
    edited_by_user: bool = False
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
