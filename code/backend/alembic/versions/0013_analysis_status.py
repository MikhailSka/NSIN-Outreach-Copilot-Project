"""analysis_status — per-conversation async-pipeline status (ADR-006)

Revision ID: 0013
Revises: 0012
Create Date: 2026-06-19 13:00:00.000000

ADR-006 moves the per-message pipeline (extract → research → draft) OFF the
ingesting request and onto a background task, so capture returns immediately. The
UI needs a persisted status to reflect on ANY page load (surviving navigation),
so this adds one ``analysis_status`` column on the ``conversations`` table:
``"ready"`` (artefacts present / no run in flight), ``"analyzing"`` (a background
pass is running), or ``"failed"`` (an infrastructure-level crash; the pipeline
itself degrades gracefully and never sets this).

``server_default="ready"`` backfills every existing/seeded conversation as ready —
they already have their artefacts — matching the ORM model and the domain default.
Pure additive change — no data migration, €0 ([[NFR-01-cost]]).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the analysis-status column to conversations (additive, default ready)."""
    op.add_column(
        "conversations",
        sa.Column(
            "analysis_status",
            sa.String(length=12),
            server_default="ready",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Drop the analysis-status column."""
    op.drop_column("conversations", "analysis_status")
