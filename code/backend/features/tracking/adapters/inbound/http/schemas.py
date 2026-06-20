"""Pydantic v2 request/response models for the FR-09/FR-10 tracking API.

These are the HTTP boundary DTOs — they never leak into the domain or application
layers. Enum fields serialize to their string values (e.g. ``"new"``) because the
shared enums are :class:`enum.StrEnum`. ``ConversationDetailResponse`` mirrors the
``ConversationDetail`` read-model: the record, its verbatim thread, and its stage
history.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    FlagVerdict,
    MessageSource,
)


class ConversationResponse(BaseModel):
    """A curated pipeline record (FR-09/FR-10)."""

    id: UUID
    contact_id: UUID
    hiring_company: str | None = None
    role_title: str | None = None
    channel: Channel
    direction: Direction
    status: ConversationStatus
    stage: ConversationStage
    outcome: ConversationOutcome | None = None
    needs_response: bool
    # ADR-006 async-pipeline status: "ready" | "analyzing" | "failed". The UI shows an
    # "Analyzing…" badge on the detail header while a background pass runs.
    analysis_status: str = "ready"
    next_action: str | None = None
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageResponse(BaseModel):
    """A single verbatim thread message (FR-09)."""

    id: UUID
    conversation_id: UUID | None = None
    direction: Direction
    channel: Channel
    body: str
    source: MessageSource
    sent_at: datetime
    external_id: str | None = None
    ingested_at: datetime | None = None


class StageEventResponse(BaseModel):
    """An append-only stage transition (FR-10)."""

    id: int
    conversation_id: UUID
    from_stage: ConversationStage | None = None
    to_stage: ConversationStage
    at: datetime | None = None


class ConversationDetailResponse(BaseModel):
    """The full conversation read-model for ``GET /conversations/{id}``."""

    conversation: ConversationResponse
    messages: list[MessageResponse] = Field(default_factory=list)
    stage_events: list[StageEventResponse] = Field(default_factory=list)


class ConversationPatchRequest(BaseModel):
    """``PATCH /conversations/{id}`` body. All fields optional; when ``stage`` is
    present a stage transition is recorded (closing requires ``outcome``)."""

    stage: ConversationStage | None = None
    outcome: ConversationOutcome | None = None
    status: ConversationStatus | None = None
    notes: str | None = None
    next_action: str | None = None


class SendRequest(BaseModel):
    """``POST /conversations/{id}/send`` body (FR-15 mark-sent).

    ``final_body`` is the user-approved text that was sent on their own channel.
    The app appends it verbatim as an outbound message; it never transmits anything
    itself (FR-15: no auto-send in v1).
    """

    final_body: str


class AddMessageRequest(BaseModel):
    """``POST /conversations/{id}/messages`` body — manually add a thread message.

    Lets the user record a reply they sent off-app (``outbound``) or a reply that
    arrived outside auto-capture (``inbound``). ``body`` must be non-empty.
    ``channel`` defaults to the conversation's channel when omitted, and ``sent_at``
    defaults to now. The message is stored verbatim with ``source = manual``.
    """

    direction: Direction
    body: str = Field(min_length=1)
    channel: Channel | None = None
    sent_at: datetime | None = None


class NoteResponse(BaseModel):
    """A free-tagged user note on a conversation (FR-09)."""

    id: UUID
    conversation_id: UUID
    body: str
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class AddNoteRequest(BaseModel):
    """``POST /conversations/{id}/notes`` body — add a free-tagged note.

    ``body`` must be non-empty. ``tags`` is a plain list of chip labels (preset or
    custom), defaulting to no tags. The note is stored verbatim.
    """

    body: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)


class ConversationListItemResponse(BaseModel):
    """One row of the FR-12 pipeline list (``GET /conversations``).

    A denormalized scan row: the conversation's list fields plus ``summary`` (from
    the extraction, FR-05) and ``goal_fit`` (the goal_fit flag verdict, FR-08).
    """

    id: UUID
    hiring_company: str | None = None
    role_title: str | None = None
    channel: Channel
    direction: Direction
    status: ConversationStatus
    stage: ConversationStage
    needs_response: bool
    updated_at: datetime
    # ADR-006 async-pipeline status ("ready" | "analyzing" | "failed"): drives the
    # per-row "Analyzing…" badge so the list reflects an in-flight pass on any load.
    analysis_status: str = "ready"
    # The real event date (FR-09): latest message's sent_at (else created_at). The list
    # row displays this so a back-imported/back-dated thread shows its true date.
    last_message_at: datetime | None = None
    summary: str | None = None
    goal_fit: FlagVerdict | None = None


class PagedConversationsResponse(BaseModel):
    """A page of FR-12 list rows plus the total count for the same filters."""

    items: list[ConversationListItemResponse] = Field(default_factory=list)
    total: int
    page: int
    page_size: int


class AnalysisStatusResponse(BaseModel):
    """The conversation's async-pipeline status for cheap polling (ADR-006).

    The single field the UI's ``AnalysisStatusWatcher`` polls every ~2s: ``"ready"``
    | ``"analyzing"`` | ``"failed"``. A tiny payload by design; an unknown id yields a
    404 via the shared ``NotFoundError`` handler, never an exception here."""

    status: str
