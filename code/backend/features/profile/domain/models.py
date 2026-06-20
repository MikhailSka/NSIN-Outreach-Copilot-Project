"""Domain models for the profile feature (FR-01).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or adapter imports. The only permitted import is
``shared.db.enums`` — a plain :class:`enum.StrEnum` value object, not persistence.

Server-managed fields (``id`` and the timestamps) are ``| None`` with a default so
a caller constructs an instance *without* them; the repository persists it and
returns a **new** frozen instance with those fields populated from the row. Mutate
via :func:`dataclasses.replace` — the domain stays immutable.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from shared.db.enums import ProfileDocType, ProfileFormat


@dataclass(frozen=True, slots=True)
class Profile:
    """One uploaded grounding document (FR-01 / RW-3).

    A document is a CV, cover letter, or other (``doc_type``). Multiple documents
    may be active at once; **every** active document feeds the AI grounding (an
    ``is_active`` document is simply one that is included in grounding). ``raw_text``
    is the extracted grounding context — never empty after parse.
    """

    filename: str
    fmt: ProfileFormat
    raw_text: str
    doc_type: ProfileDocType = ProfileDocType.cv
    is_active: bool = True
    # Server-assigned on persist.
    id: UUID | None = None
    parsed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Goals:
    """The owner's goals profile (FR-01) — an advisory input to fit scoring.

    Effectively a singleton in single-user v1. Empty ``target_roles`` is allowed
    (FR-01 warns, does not reject). Editable independently of the CV upload.
    """

    target_roles: list[str] = field(default_factory=list)
    avoid_roles: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    deal_breakers: list[str] = field(default_factory=list)
    allow_strategic_exceptions: bool = True
    notes: str | None = None
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
