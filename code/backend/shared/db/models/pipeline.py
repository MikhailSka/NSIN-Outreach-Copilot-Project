"""Pipeline core (FR-09/FR-10/FR-04): contacts → conversations → messages."""

import uuid
from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import (
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageCategory,
    MessageSource,
)
from shared.db.models._types import created_at, pg_enum, ts_now, updated_at, uuid_pk


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str | None] = mapped_column(sa.String(255))
    recruiter_company: Mapped[str | None] = mapped_column(sa.String(255))
    email: Mapped[str | None] = mapped_column(sa.String(255))
    linkedin_url: Mapped[str | None] = mapped_column(sa.String(512))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        # Unique-when-present: Postgres treats NULLs as distinct.
        sa.Index("uniq_contacts_email", "email", unique=True),
    )


class Conversation(Base):
    """Curated pipeline record (FR-09/FR-10). One per opportunity."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = uuid_pk()
    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("contacts.id"), nullable=False
    )
    hiring_company: Mapped[str | None] = mapped_column(sa.String(255))
    role_title: Mapped[str | None] = mapped_column(sa.String(255))
    channel: Mapped[Channel] = mapped_column(pg_enum(Channel, "channel"), nullable=False)
    direction: Mapped[Direction] = mapped_column(
        pg_enum(Direction, "direction"),
        nullable=False,
        server_default=Direction.inbound.value,
    )
    status: Mapped[ConversationStatus] = mapped_column(
        pg_enum(ConversationStatus, "conversation_status"),
        nullable=False,
        server_default=ConversationStatus.open.value,
    )
    stage: Mapped[ConversationStage] = mapped_column(
        pg_enum(ConversationStage, "conversation_stage"),
        nullable=False,
        server_default=ConversationStage.new.value,
    )
    outcome: Mapped[ConversationOutcome | None] = mapped_column(
        pg_enum(ConversationOutcome, "conversation_outcome")
    )
    needs_response: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    # ADR-006: the async-pipeline status surfaced to the UI — "ready" (artefacts
    # present / idle), "analyzing" (a background extract→research→draft pass is in
    # flight), or "failed" (an infra-level crash; the pipeline itself degrades
    # gracefully and never sets this). Defaults to "ready" so a seeded/back-imported
    # conversation reads as done.
    analysis_status: Mapped[str] = mapped_column(
        sa.String(12), nullable=False, server_default="ready"
    )
    next_action: Mapped[str | None] = mapped_column(sa.String(255))
    notes: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        sa.Index("ix_conversations_contact_id", "contact_id"),
        sa.Index("idx_conv_status_needs", "status", "needs_response"),
        sa.Index("ix_conversations_stage", "stage"),
        sa.Index("ix_conversations_direction", "direction"),
        sa.Index("ix_conversations_updated_at", "updated_at"),
    )


class Message(Base):
    """Full verbatim thread (FR-09) plus relevance-gate fields (FR-04)."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = uuid_pk()
    # NULL = skipped/not-relevant bucket (FR-04) — intentionally nullable.
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE")
    )
    direction: Mapped[Direction] = mapped_column(pg_enum(Direction, "direction"), nullable=False)
    channel: Mapped[Channel] = mapped_column(pg_enum(Channel, "channel"), nullable=False)
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    source: Mapped[MessageSource] = mapped_column(
        pg_enum(MessageSource, "message_source"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(sa.String(255))
    sent_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False
    )
    ingested_at: Mapped[datetime] = ts_now()
    is_recruitment: Mapped[bool | None] = mapped_column(sa.Boolean)
    category: Mapped[MessageCategory | None] = mapped_column(
        pg_enum(MessageCategory, "message_category")
    )
    classification_confidence: Mapped[Decimal | None] = mapped_column(sa.Numeric(3, 2))
    classified_by: Mapped[str | None] = mapped_column(sa.String(120))
    processed: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )

    __table_args__ = (
        sa.Index("ix_messages_conversation_id", "conversation_id"),
        sa.Index("idx_msg_thread_order", "conversation_id", "sent_at"),
        sa.Index("uniq_msg_external", "external_id", unique=True),
        sa.Index("ix_messages_is_recruitment", "is_recruitment"),
    )


class ConversationNote(Base):
    """A user note on a conversation — MULTIPLE per conversation, each free-tagged.

    Replaces the single ``conversations.notes`` text field (FR-09): the user adds as many
    notes as they like and tags each with simple chips (preset or custom, stored as a JSONB
    string array). Cascade-deleted with its conversation.
    """

    __tablename__ = "conversation_notes"

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    tags: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        sa.Index("ix_conversation_notes_conversation_id", "conversation_id"),
    )
