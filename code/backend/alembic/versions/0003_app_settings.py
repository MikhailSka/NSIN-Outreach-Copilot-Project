"""app_settings (SET-1: runtime, UI-configurable LLM settings)

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-02 09:00:00.000000

SET-1 adds runtime LLM provider settings the user can change from the dashboard
(provider / model / Ollama base URL / optional Anthropic + Gemini keys) instead
of only via env. This migration creates the single-row ``app_settings`` table.

Server defaults mirror the ``AppSettings`` ORM model so an empty row resolves to
the safe ``fake`` provider. No data is touched on the existing seeded DB — this
is a pure additive table create.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "app_settings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "llm_provider",
            sa.String(length=50),
            server_default="fake",
            nullable=False,
        ),
        sa.Column(
            "llm_model",
            sa.String(length=120),
            server_default="claude-sonnet-4",
            nullable=False,
        ),
        sa.Column(
            "ollama_base_url",
            sa.String(length=255),
            server_default="http://host.docker.internal:11434",
            nullable=False,
        ),
        sa.Column("anthropic_api_key", sa.String(length=255), nullable=True),
        sa.Column("gemini_api_key", sa.String(length=255), nullable=True),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_app_settings"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("app_settings")
