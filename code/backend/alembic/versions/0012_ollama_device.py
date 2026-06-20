"""ollama_device — persisted GPU/CPU choice for the bundled engine (SET-2)

Revision ID: 0012
Revises: 0011
Create Date: 2026-06-19 12:00:00.000000

SET-2 turns the bundled Ollama engine's compute device into a UI-selectable,
persisted setting instead of the ``OLLAMA_DEVICE`` env var. This adds one
``ollama_device`` column on the singleton ``app_settings`` row: ``"gpu"`` (the
default — reserve the host NVIDIA GPU) or ``"cpu"`` (no device request). The
``StartOllama`` use-case reads it so the "Start Ollama" button boots the engine
on the chosen device; the engine recreates the container on a device change.

``server_default="gpu"`` keeps the recommended GPU path the default for a freshly
created row, matching the ORM model and the domain ``DEFAULT_OLLAMA_DEVICE``. Pure
additive change — no data backfill, €0 ([[NFR-01-cost]]).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the GPU/CPU device column to app_settings (additive, default gpu)."""
    op.add_column(
        "app_settings",
        sa.Column(
            "ollama_device",
            sa.String(length=10),
            server_default="gpu",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Drop the device column."""
    op.drop_column("app_settings", "ollama_device")
