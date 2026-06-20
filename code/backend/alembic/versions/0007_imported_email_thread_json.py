"""imported_email.thread_json for thread decomposition (FR-02 / ADR-014)

Revision ID: 0007
Revises: 0006
Create Date: 2026-06-14 10:00:00.000000

The staged import now stores each thread **decomposed into its directioned messages**
(inbound "from them" / outbound "from me") so a conversation renders as a chat. The
``body`` column keeps a short flattened preview for the cheap triage step; this new
``thread_json`` column holds the JSON array of messages that Stage 3 consolidates into
real ``message`` rows. Nullable so existing rows (and the incremental poll path, which
does not set it) are unaffected.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "imported_email", sa.Column("thread_json", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("imported_email", "thread_json")
