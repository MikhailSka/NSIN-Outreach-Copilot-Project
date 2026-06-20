"""conversation_notes — multiple user notes per conversation, each free-tagged (FR-09)

Revision ID: 0014
Revises: 0013
Create Date: 2026-06-20 18:00:00.000000

Replaces the single ``conversations.notes`` text field with a one-to-many
``conversation_notes`` table so the user can keep MANY notes per conversation and tag
each with simple chips (a JSONB string array). Existing single notes are copied across as
one note (no data loss); the old ``conversations.notes`` column is LEFT in place for
backward-compatibility and simply stops being used by the app.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the conversation_notes table and carry existing single notes across."""
    op.create_table(
        "conversation_notes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_conversation_notes_conversation_id",
        "conversation_notes",
        ["conversation_id"],
    )
    # Carry any existing single note over as one tagged-less note (no data loss).
    op.execute(
        """
        INSERT INTO conversation_notes (id, conversation_id, body, tags, created_at)
        SELECT gen_random_uuid(), id, notes, '[]'::jsonb, COALESCE(updated_at, now())
        FROM conversations
        WHERE notes IS NOT NULL AND btrim(notes) <> ''
        """
    )


def downgrade() -> None:
    """Drop the conversation_notes table (the legacy ``conversations.notes`` stays)."""
    op.drop_index(
        "ix_conversation_notes_conversation_id", table_name="conversation_notes"
    )
    op.drop_table("conversation_notes")
