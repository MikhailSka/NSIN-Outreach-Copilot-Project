"""AI-raw artifacts (FR-05/06/07/08): extractions, research briefs, drafts, flags.

Kept separate from the curated ``conversations`` record so user edits and AI
re-runs never clobber each other. ``extractions`` and ``research_briefs`` are 1:1
with a conversation (DBML ``ref: -``), enforced here by a UNIQUE conversation_id.
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import (
    DraftTone,
    EmploymentType,
    FlagSeverity,
    FlagType,
    FlagVerdict,
    OutreachIntent,
    RemoteMode,
    Seniority,
)
from shared.db.models._types import created_at, pg_enum, ts_now, updated_at, uuid_pk


class Extraction(Base):
    """AI-extracted structured data (FR-05). User-editable; never fabricated."""

    __tablename__ = "extractions"

    id: Mapped[uuid.UUID] = uuid_pk()
    # 1:1 current understanding of the conversation.
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="CASCADE")
    )
    hiring_company: Mapped[str | None] = mapped_column(sa.String(255))
    recruiter_company: Mapped[str | None] = mapped_column(sa.String(255))
    is_via_agency: Mapped[bool | None] = mapped_column(sa.Boolean)
    role_title: Mapped[str | None] = mapped_column(sa.String(255))
    recruiter_name: Mapped[str | None] = mapped_column(sa.String(255))
    seniority: Mapped[Seniority | None] = mapped_column(pg_enum(Seniority, "seniority"))
    employment_type: Mapped[EmploymentType | None] = mapped_column(
        pg_enum(EmploymentType, "employment_type")
    )
    location: Mapped[str | None] = mapped_column(sa.String(255))
    remote: Mapped[RemoteMode | None] = mapped_column(pg_enum(RemoteMode, "remote_mode"))
    compensation: Mapped[str | None] = mapped_column(sa.String(255))
    tech_stack: Mapped[list[Any] | None] = mapped_column(JSONB)
    key_points: Mapped[list[Any] | None] = mapped_column(JSONB)
    job_url: Mapped[str | None] = mapped_column(sa.String(512))
    intent: Mapped[OutreachIntent | None] = mapped_column(
        pg_enum(OutreachIntent, "outreach_intent")
    )
    summary: Mapped[str] = mapped_column(sa.String(280), nullable=False)
    confidence: Mapped[Any] = mapped_column(JSONB, nullable=False)
    edited_by_user: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        sa.UniqueConstraint("conversation_id", name="uq_extractions_conversation_id"),
        sa.Index("ix_extractions_source_message_id", "source_message_id"),
    )


class ResearchBrief(Base):
    """Company plus position brief (FR-06)."""

    __tablename__ = "research_briefs"

    id: Mapped[uuid.UUID] = uuid_pk()
    # 1:1 per conversation.
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    researched_company: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    company_summary: Mapped[str | None] = mapped_column(sa.Text)
    company_size: Mapped[str | None] = mapped_column(sa.String(120))
    news: Mapped[list[Any] | None] = mapped_column(JSONB)
    sources: Mapped[Any] = mapped_column(JSONB, nullable=False)
    position_source_url: Mapped[str | None] = mapped_column(sa.String(512))
    position_requirements: Mapped[Any | None] = mapped_column(JSONB)
    position_responsibilities: Mapped[Any | None] = mapped_column(JSONB)
    relevance_notes: Mapped[str | None] = mapped_column(sa.Text)
    fit_flags: Mapped[Any | None] = mapped_column(JSONB)
    generated_at: Mapped[datetime] = ts_now()

    __table_args__ = (
        sa.UniqueConstraint("conversation_id", name="uq_research_briefs_conversation_id"),
    )


class Draft(Base):
    """Reply drafts (FR-07). 1:N keeps regeneration/edit history."""

    __tablename__ = "drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    tone: Mapped[DraftTone] = mapped_column(
        pg_enum(DraftTone, "draft_tone"),
        nullable=False,
        server_default=DraftTone.warm_professional.value,
    )
    length_target: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("150")
    )
    included_points: Mapped[list[Any] | None] = mapped_column(JSONB)
    edited_body: Mapped[str | None] = mapped_column(sa.Text)
    edited_by_user: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    is_current: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.true()
    )
    generated_at: Mapped[datetime] = ts_now()

    __table_args__ = (
        sa.Index("ix_drafts_conversation_id", "conversation_id"),
        sa.Index("idx_draft_current", "conversation_id", "is_current"),
    )


class Flag(Base):
    """Advisory fit/gap/confidence flags (FR-08). Never filters; only informs."""

    __tablename__ = "flags"

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[FlagType] = mapped_column(pg_enum(FlagType, "flag_type"), nullable=False)
    verdict: Mapped[FlagVerdict | None] = mapped_column(pg_enum(FlagVerdict, "flag_verdict"))
    target: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    message: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    severity: Mapped[FlagSeverity] = mapped_column(
        pg_enum(FlagSeverity, "flag_severity"),
        nullable=False,
        server_default=FlagSeverity.info.value,
    )
    user_note: Mapped[str | None] = mapped_column(sa.Text)
    dismissed: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.false()
    )
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        sa.Index("ix_flags_conversation_id", "conversation_id"),
        sa.Index("idx_flag_conv_type", "conversation_id", "type"),
    )
