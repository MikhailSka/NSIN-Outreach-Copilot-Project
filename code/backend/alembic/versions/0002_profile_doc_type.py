"""profile doc_type (RW-3: multiple grounding documents)

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-01 12:00:00.000000

RW-3 turns the single active profile into MULTIPLE uploaded grounding documents
(CV, cover letter, others), all of which feed the AI grounding. This migration:

1. Creates the ``profile_doc_type`` PG enum (``cv`` / ``cover_letter`` / ``other``).
2. Adds a NOT NULL ``doc_type`` column to ``profiles`` with server default ``'cv'``
   so every existing row backfills to ``cv`` automatically.

No data is removed; ``is_active`` keeps its meaning (now: a document included in
grounding — multiple rows may be active).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


profile_doc_type = postgresql.ENUM(
    "cv", "cover_letter", "other", name="profile_doc_type", create_type=False
)


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    profile_doc_type.create(bind, checkfirst=True)

    op.add_column(
        "profiles",
        sa.Column(
            "doc_type",
            profile_doc_type,
            nullable=False,
            server_default="cv",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("profiles", "doc_type")

    bind = op.get_bind()
    profile_doc_type.drop(bind, checkfirst=True)
