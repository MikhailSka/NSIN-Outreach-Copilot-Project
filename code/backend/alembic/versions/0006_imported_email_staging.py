"""imported_email staging table for staged Gmail import (FR-02 / ADR-014)

Revision ID: 0006
Revises: 0005
Create Date: 2026-06-13 19:30:00.000000

The Gmail history import runs in three batched stages (load → triage → analyze).
This table is the raw landing zone for Stage 1: every fetched message is stored
verbatim with ``status='pending'`` before any AI runs. Triage flips it to
``relevant`` / ``not_relevant``; analyze promotes a relevant row to a conversation
and marks it ``analyzed``. ``external_id`` is unique (the dedup set future syncs
check against); ``status`` is indexed so each stage cheaply selects its next batch.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

import_status = postgresql.ENUM(
    "pending", "relevant", "not_relevant", "analyzed",
    name="import_status", create_type=False,
)


def upgrade() -> None:
    """Upgrade schema."""
    import_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "imported_email",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("from_address", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=998), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("received_at", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("status", import_status, server_default="pending", nullable=False),
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column(
            "imported_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_imported_email_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_imported_email")),
    )
    op.create_index(
        "uniq_imported_email_external", "imported_email", ["external_id"], unique=True
    )
    op.create_index(
        "ix_imported_email_status", "imported_email", ["status"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_imported_email_status", table_name="imported_email")
    op.drop_index("uniq_imported_email_external", table_name="imported_email")
    op.drop_table("imported_email")
    import_status.drop(op.get_bind(), checkfirst=True)
