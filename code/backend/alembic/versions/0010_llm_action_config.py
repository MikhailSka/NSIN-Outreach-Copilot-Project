"""llm_action_config — per-AI-action provider/model/prompt overrides (FR-14 / ADR-015)

Revision ID: 0010
Revises: 0009
Create Date: 2026-06-14 16:00:00.000000

FR-14 turns the single global ``{provider, model}`` on ``app_settings`` into a
**per-action** override with a global-default fallback. This adds one nullable
``llm_action_config`` JSONB column holding a sparse map of
``action_id -> {provider?, model?, prompt?}`` keyed by the canonical AI-action ids
(ADR-015: ``filter`` / ``extract`` / ``research`` / ``draft`` / ``ai_edit``).

A per-action entry is **sparse** — it overrides only the keys it sets; unset keys
inherit the global default columns (``llm_provider`` / ``llm_model``). A NULL / ``{}``
column reproduces today's single-provider behaviour exactly, so this is a pure additive
change with no data backfill and the €0 default ([[NFR-01-cost]]) is untouched.

JSONB (not JSON) so the map is stored decomposed/queryable and to match how Postgres
handles structured config; the column is nullable with no server default — the ORM /
repository treat absent as the empty map.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable per-action override map to app_settings (additive)."""
    op.add_column(
        "app_settings",
        sa.Column(
            "llm_action_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Drop the per-action override column."""
    op.drop_column("app_settings", "llm_action_config")
