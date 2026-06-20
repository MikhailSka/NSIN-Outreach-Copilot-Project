"""gmail poll cursor for incremental sync (FR-02 / ADR-014)

Revision ID: 0005
Revises: 0004
Create Date: 2026-06-13 18:00:00.000000

FR-02 gains a UI-triggered **sync** with a count-based **history backfill** (50/100/
1000) on first connect and **incremental** syncs thereafter. The resume point — the
epoch-seconds ``internalDate`` of the newest ingested message — is persisted on the
singleton ``app_settings`` row as ``gmail_poll_cursor``. NULL means "never synced"
(the dashboard shows the backfill prompt); a set value means "synced" (the Sync
button fetches only messages after it). It is a non-personal timestamp, never echoed
over the API ([[NFR-02]]); ``GET /settings`` exposes only a ``gmail_backfilled``
boolean derived from it.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "app_settings", sa.Column("gmail_poll_cursor", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("app_settings", "gmail_poll_cursor")
