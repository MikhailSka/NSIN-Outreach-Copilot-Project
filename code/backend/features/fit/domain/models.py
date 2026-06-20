"""Domain models for the fit/gap/confidence feature (FR-08).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or Pydantic imports. The only permitted import is
``shared.db.enums`` — plain :class:`enum.StrEnum` value objects, not persistence.

FR-08 is **advisory**: flags only inform the user, they NEVER reject or filter a
conversation. A :class:`Flag` is one highlight (goal fit, profile gap, low
confidence, or an ambiguous employer); :class:`FitContext` is the assembled,
read-only input the pure rules consume to derive those flags — it is built by the
orchestrator from goals + extraction + brief + the active profile so the rules
themselves stay free of any feature dependency.

Why server-managed fields are ``| None`` with a default: ``id`` and
``created_at`` are assigned by PostgreSQL. A caller constructs an instance
*without* them; the repository persists it and returns a **new** frozen instance
with those fields populated. Mutate via :func:`dataclasses.replace` — the domain
stays immutable. Mutable defaults use ``field(default_factory=...)`` so instances
never share a list/dict.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from shared.db.enums import FlagSeverity, FlagType, FlagVerdict


@dataclass(frozen=True, slots=True)
class Flag:
    """One advisory fit/gap/confidence highlight for a conversation (FR-08).

    ``type`` says what kind of highlight it is; ``target`` names the thing it is
    about (the role title, a missing requirement, a low-confidence field, or
    ``"company"``); ``message`` is the human-readable note shown in the UI.
    ``verdict`` is only set for ``goal_fit`` flags. ``user_note`` / ``dismissed``
    capture the user's response — a flag is never auto-removed, only dismissed.
    """

    conversation_id: UUID
    type: FlagType
    target: str
    message: str
    severity: FlagSeverity = FlagSeverity.info
    verdict: FlagVerdict | None = None
    user_note: str | None = None
    dismissed: bool = False
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FitContext:
    """Read-only input the pure FR-08 rules consume to derive flags.

    Assembled by the orchestrator from several features (goals + extraction +
    research brief + active profile) so the rules in ``rules.py`` need to know
    about none of them. Every field is optional/empty by default so a minimal
    context simply yields no flags. List/dict defaults use
    ``field(default_factory=...)`` so instances never share mutable state.
    """

    target_roles: list[str] = field(default_factory=list)
    avoid_roles: list[str] = field(default_factory=list)
    allow_strategic_exceptions: bool = True
    role_title: str | None = None
    position_requirements: list[str] = field(default_factory=list)
    profile_text: str | None = None
    field_confidence: dict[str, float] = field(default_factory=dict)
    is_via_agency: bool = False
    hiring_company: str | None = None
    recruiter_company: str | None = None
