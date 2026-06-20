"""gmail oauth runtime config (FR-02 / ADR-013)

Revision ID: 0004
Revises: 0003
Create Date: 2026-06-13 12:00:00.000000

FR-02 gains a UI-driven Gmail **Connect** flow: instead of mounting OAuth files and
setting env paths, the user pastes their OAuth client and authorizes read-only
access from the settings page. This stores, on the singleton ``app_settings`` row,
the OAuth **client id / secret** (needed to build the consent URL and refresh) and
the authorized-user **token** JSON (the connected state). All three are nullable —
a fresh row is simply "not connected". Secrets are never returned over the API
(the HTTP layer exposes a ``gmail_connected`` boolean only).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "app_settings", sa.Column("gmail_client_id", sa.Text(), nullable=True)
    )
    op.add_column(
        "app_settings", sa.Column("gmail_client_secret", sa.Text(), nullable=True)
    )
    op.add_column(
        "app_settings", sa.Column("gmail_token", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("app_settings", "gmail_token")
    op.drop_column("app_settings", "gmail_client_secret")
    op.drop_column("app_settings", "gmail_client_id")
