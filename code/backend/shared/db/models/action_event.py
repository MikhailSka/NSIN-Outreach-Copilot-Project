"""The analytics action-event log (FR-13 / ADR-016). Source for time-saved.

An append-only row is written each time a value-bearing action occurs; FR-13's
per-action time-saved sums ``baseline[action_type].(manual − assisted)`` over the rows
in range. The two timestamps mirror the event-vs-audit split on ``message``:

* ``occurred_at`` — the **event date**, the bucketing / "today" key (the email's
  ``sent_at`` / ``received_at`` for capture-linked actions, the action moment for
  research/draft/ai_edit). A backdated import therefore lands in its real period.
* ``created_at`` — row-insert audit only.

``conversation_id`` is **nullable** with ``ON DELETE SET NULL`` (ADR-016): some events
precede any conversation (a bulk import before triage) and the analytics history must
survive a conversation delete — the log is append-only history, not a live foreign view.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import ActionEventType
from shared.db.models._types import created_at, pg_enum, uuid_pk


class ActionEvent(Base):
    """One logged value-bearing action (FR-13 / ADR-016)."""

    __tablename__ = "action_event"

    id: Mapped[uuid.UUID] = uuid_pk()
    action_type: Mapped[ActionEventType] = mapped_column(
        pg_enum(ActionEventType, "action_event_type"), nullable=False
    )
    # Nullable + ON DELETE SET NULL: an import may precede any conversation, and a
    # conversation delete must NOT erase analytics history (ADR-016).
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    # The EVENT date — the bucketing / "today" key (not insert time). Set by the
    # recording call site; no server default, so a backdated event keeps its real date.
    occurred_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        sa.Index("ix_action_event_occurred_at", "occurred_at"),
        sa.Index("ix_action_event_action_type", "action_type"),
    )
