"""action_event — the analytics value-action log (FR-13 / ADR-016)

Revision ID: 0011
Revises: 0010
Create Date: 2026-06-14 18:00:00.000000

FR-13 item 3 replaces the volume-scaled time-saved metric with a per-action weighted
sum over **work actually done**. That reads a new append-only ``action_event`` log: one
row per value-bearing action, weighted by ``baseline[action_type].(manual − assisted)``.

The ``action_event_type`` PG enum is the ADR-016 **superset** — the five ADR-015 AI
actions (``filter`` / ``extract`` / ``research`` / ``draft`` / ``ai_edit``) plus the
non-AI value events (``import`` / ``message_added`` / ``note_added``). ``occurred_at`` is
the **event date** (the bucketing / "today" key), ``created_at`` is insert audit only.
``conversation_id`` is nullable with ``ON DELETE SET NULL`` so analytics history survives
a conversation delete (ADR-016). Indexes on ``occurred_at`` (bucketing) and
``action_type`` (weighting). Pure additive change — no data backfill, €0 ([[NFR-01-cost]]).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The ADR-016 superset of value-bearing action ids (AI subset == ADR-015 + non-AI events).
_ACTION_EVENT_TYPE = postgresql.ENUM(
    "filter",
    "extract",
    "research",
    "draft",
    "ai_edit",
    "import",
    "message_added",
    "note_added",
    name="action_event_type",
    create_type=False,
)


def upgrade() -> None:
    """Create the action_event_type enum and the append-only action_event table."""
    _ACTION_EVENT_TYPE.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "action_event",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("action_type", _ACTION_EVENT_TYPE, nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("occurred_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_action_event"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_action_event_conversation_id_conversations",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_action_event_occurred_at", "action_event", ["occurred_at"])
    op.create_index("ix_action_event_action_type", "action_event", ["action_type"])


def downgrade() -> None:
    """Drop the action_event table and its enum type."""
    op.drop_index("ix_action_event_action_type", table_name="action_event")
    op.drop_index("ix_action_event_occurred_at", table_name="action_event")
    op.drop_table("action_event")
    _ACTION_EVENT_TYPE.drop(op.get_bind(), checkfirst=True)
