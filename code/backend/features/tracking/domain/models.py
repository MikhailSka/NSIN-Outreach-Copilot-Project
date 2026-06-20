"""Domain model for the tracking feature (FR-09/FR-10).

PURE domain layer (ADR-003 hexagonal boundary): these are frozen dataclasses with
**no** SQLAlchemy, FastAPI, or adapter imports. The only permitted import is
``shared.db.enums`` — plain :class:`enum.StrEnum` value objects, not persistence.

Why server-managed fields are ``| None`` with a default:
``id`` and the timestamps (``created_at``/``updated_at``/``ingested_at``/``at``,
and ``StageEvent.id`` which is a BIGINT identity) are assigned by PostgreSQL.
A caller therefore constructs an instance *without* them; the repository persists
it and returns a **new** frozen instance with those fields populated from the row.
Frozen dataclasses keep the domain immutable — mutate via :func:`dataclasses.replace`.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    FlagVerdict,
    MessageCategory,
    MessageSource,
)


@dataclass(frozen=True, slots=True)
class Contact:
    """A recruiter / sender. ``email`` is the strong match key (unique-when-present)."""

    name: str | None = None
    recruiter_company: str | None = None
    email: str | None = None
    linkedin_url: str | None = None
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Conversation:
    """A curated pipeline record — one per opportunity (FR-09/FR-10).

    ``direction``/``status``/``stage``/``needs_response`` carry the schema's
    server defaults (inbound / open / new / false): leave them ``None`` on insert
    and the repository returns the values the database seeded.

    ``analysis_status`` (ADR-006) reflects the async pipeline: ``"ready"`` (idle /
    artefacts present), ``"analyzing"`` (a background extract→research→draft pass is
    in flight), or ``"failed"`` (an infra-level crash). It defaults to ``"ready"`` —
    the same DB backfill — so a freshly-constructed record reads as done.
    """

    contact_id: UUID
    hiring_company: str | None = None
    role_title: str | None = None
    channel: Channel = Channel.email
    direction: Direction | None = None
    status: ConversationStatus | None = None
    stage: ConversationStage | None = None
    outcome: ConversationOutcome | None = None
    needs_response: bool | None = None
    analysis_status: str = "ready"
    next_action: str | None = None
    notes: str | None = None
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Message:
    """A single thread message stored **verbatim** (FR-09).

    ``conversation_id`` is intentionally optional: ``None`` is the FR-04
    not-relevant bucket. ``external_id`` is unique-when-present (dedupe, FR-11).
    The classification fields (``is_recruitment`` … ``classified_by``) are filled
    later by FR-04/FR-05; they default to unset here.
    """

    direction: Direction
    channel: Channel
    body: str
    source: MessageSource
    sent_at: datetime
    conversation_id: UUID | None = None
    external_id: str | None = None
    is_recruitment: bool | None = None
    category: MessageCategory | None = None
    classification_confidence: Decimal | None = None
    classified_by: str | None = None
    processed: bool | None = None
    # Server-assigned on persist.
    id: UUID | None = None
    ingested_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class StageEvent:
    """An append-only stage transition (FR-10), source for the funnel (FR-13).

    ``from_stage`` is ``None`` for the first transition (initial entry). ``id`` is
    a BIGINT identity assigned by the database, and ``at`` defaults server-side.
    """

    conversation_id: UUID
    to_stage: ConversationStage
    from_stage: ConversationStage | None = None
    # Server-assigned on persist.
    id: int | None = None
    at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Note:
    """A free-tagged user note on a conversation (FR-09) — MANY per conversation.

    Replaces the single ``Conversation.notes`` text field: the user keeps as many notes
    as they like, each tagged with simple chips (preset or custom) carried as a plain
    ``list[str]``. ``id`` is a UUID and ``created_at`` defaults server-side, so a caller
    constructs a note *without* them and the repository returns a new frozen instance with
    those fields populated from the row.
    """

    conversation_id: UUID
    body: str
    tags: list[str] = field(default_factory=list)
    # Server-assigned on persist.
    id: UUID | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ConversationDetail:
    """A conversation together with its verbatim thread and stage history (FR-09).

    This is the read-model returned by ``GetConversationDetail`` and serialized by
    the HTTP layer for ``GET /conversations/{id}``: the curated record, every
    message ordered by ``sent_at``, and every stage transition ordered by ``at``.
    """

    conversation: Conversation
    messages: list[Message]
    stage_events: list[StageEvent]


@dataclass(frozen=True, slots=True)
class ConversationListItem:
    """One row of the FR-12 pipeline list (a read-model, not a persisted entity).

    A denormalized projection of a conversation enriched for the dashboard: the
    list-scan fields off ``conversations`` plus two joined extras — ``summary``
    from the 1:1 extraction (FR-05) and ``goal_fit`` from the conversation's
    ``goal_fit`` flag verdict (FR-08). ``hiring_company`` / ``role_title`` fall
    back to the extraction's values when the curated record's are null (the query
    adapter resolves that), so a freshly-pasted conversation still shows a label.
    """

    id: UUID
    hiring_company: str | None
    role_title: str | None
    channel: Channel
    direction: Direction
    status: ConversationStatus
    stage: ConversationStage
    needs_response: bool
    updated_at: datetime
    # ADR-006 async-pipeline status ("ready" / "analyzing" / "failed"): drives the
    # per-row "Analyzing…" badge so the list reflects an in-flight pass on any load.
    analysis_status: str = "ready"
    summary: str | None = None
    goal_fit: FlagVerdict | None = None
    # The conversation's real event date (FR-09): the latest message's ``sent_at``,
    # falling back to ``created_at`` when message-less. Drives the list row's displayed
    # date so a back-imported/back-dated thread shows its true date, not ingest time.
    last_message_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ConversationFilters:
    """The combinable list filters for FR-12 (all AND-ed) plus pagination.

    Every filter is optional; an unset filter is simply not applied. ``company`` is
    a case-insensitive substring match on the hiring company; the enum filters are
    exact. ``page`` is 1-based. These are plain value objects the HTTP layer builds
    from the query string and the query adapter translates into SQL.
    """

    stage: ConversationStage | None = None
    company: str | None = None
    channel: Channel | None = None
    status: ConversationStatus | None = None
    needs_response: bool | None = None
    direction: Direction | None = None
    goal_fit: FlagVerdict | None = None
    page: int = 1
    page_size: int = 20


@dataclass(frozen=True, slots=True)
class PagedConversations:
    """A page of FR-12 list rows plus the total row count for the same filters.

    ``total`` is the count *before* pagination (so the UI can render page controls);
    ``items`` is just the current page. ``page`` / ``page_size`` echo the request.
    """

    items: list[ConversationListItem]
    total: int
    page: int
    page_size: int
