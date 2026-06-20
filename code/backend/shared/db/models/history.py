"""Append-only stage history (FR-10). Source for the funnel (FR-13)."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import ConversationStage
from shared.db.models._types import pg_enum, ts_now


class StageEvent(Base):
    """Append-only stage transition. PK is a BIGINT identity (not a UUID): rows
    are dense, monotonic, and never updated, so a cheap sequence beats a UUID."""

    __tablename__ = "stage_events"

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_stage: Mapped[ConversationStage | None] = mapped_column(
        pg_enum(ConversationStage, "conversation_stage")
    )
    to_stage: Mapped[ConversationStage] = mapped_column(
        pg_enum(ConversationStage, "conversation_stage"), nullable=False
    )
    at: Mapped[datetime] = ts_now()

    __table_args__ = (
        sa.Index("ix_stage_events_conversation_id", "conversation_id"),
        sa.Index("idx_stage_events_seq", "conversation_id", "at"),
    )
