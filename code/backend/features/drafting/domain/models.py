"""Domain models for the drafting feature (FR-07).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or Pydantic imports.

``DraftContext`` is the read-only input the use-case assembles from the upstream
extraction + research brief (the orchestrator passes it in a later increment).
Keeping it a local dataclass — rather than importing ``features.extraction`` or
``features.research`` — is what keeps this feature self-contained: drafting never
depends on a sibling feature. Every field is optional so a draft can still be
produced from a thin context; ``key_points`` / ``position_requirements`` ground
the fit points the model is allowed to make (FR-07: only profile- and
requirement-backed claims, never fabricated).

``Draft`` is the persisted reply (1:N per conversation, exactly one
``is_current=True`` at a time). ``included_points`` records the fit points the
model actually used; ``edited_body`` / ``edited_by_user`` hold a later manual
revision (no edit endpoint this increment). Server-managed ``id`` /
``generated_at`` are ``| None`` with a default: a caller constructs an instance
*without* them and the repository returns a **new** frozen instance with those
populated. Mutate via :func:`dataclasses.replace`; list defaults use
``field(default_factory=list)`` so instances never share a list.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from shared.db.enums import ConversationStage, DraftTone


@dataclass(frozen=True, slots=True)
class ThreadMessage:
    """One prior message in the conversation, fed to drafting for context (FR-07).

    ``from_candidate`` marks the user's own outbound replies (rendered as "You"),
    everything else is the recruiter's side ("Recruiter"); ``body`` is the text. A
    plain dataclass so the drafting feature never imports the tracking ``Message``.
    """

    from_candidate: bool
    body: str


@dataclass(frozen=True, slots=True)
class DraftContext:
    """Grounding context for a tailored reply (FR-07 input DTO).

    Assembled by the orchestrator from the extraction + research brief + the
    conversation itself, and passed to
    :class:`~features.drafting.application.use_cases.generate_draft.GenerateDraft`.
    ``key_points`` are notable facts about the role/company; ``position_requirements``
    are the role's stated requirements — together they bound the fit points the
    model may assert, every one of which must also be grounded in the profile.

    The recruiter/position fields make the reply SPECIFIC and let the model address
    the recruiter by name (so it never falls back to a "[Recruiter Name]" placeholder),
    and ``stage`` + ``thread`` tell the model WHERE the conversation is — so a thread
    already at the interview/offer stage gets a confirmation, not a generic
    first-contact pitch (FR-10).
    """

    hiring_company: str | None = None
    role_title: str | None = None
    key_points: list[str] = field(default_factory=list)
    position_requirements: list[str] = field(default_factory=list)
    relevance_notes: str | None = None
    # Recruiter + position detail (FR-05 extraction) — addressed by name, grounded in
    # the real specifics rather than generic "the role at the company".
    recruiter_name: str | None = None
    recruiter_company: str | None = None
    is_via_agency: bool = False
    seniority: str | None = None
    employment_type: str | None = None
    location: str | None = None
    compensation: str | None = None
    tech_stack: list[str] = field(default_factory=list)
    job_url: str | None = None
    intent: str | None = None
    summary: str | None = None
    # Conversation state (FR-10): the current stage and the prior messages, so the
    # reply matches where the thread actually is instead of always opening cold.
    stage: ConversationStage | None = None
    thread: list[ThreadMessage] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Draft:
    """A tailored reply draft for one conversation (FR-07).

    1:N with a conversation so regeneration keeps history; ``is_current`` marks the
    live one (exactly one ``True`` per conversation). ``included_points`` are the
    fit points the model used (for transparency / FR-08). ``length_target`` is the
    requested word count. ``edited_body`` / ``edited_by_user`` capture a later user
    revision. ``id`` / ``generated_at`` are assigned by PostgreSQL on persist.
    """

    conversation_id: UUID
    body: str
    tone: DraftTone = DraftTone.warm_professional
    length_target: int = 150
    included_points: list[str] = field(default_factory=list)
    edited_body: str | None = None
    edited_by_user: bool = False
    is_current: bool = True
    # Server-assigned on persist.
    id: UUID | None = None
    generated_at: datetime | None = None
