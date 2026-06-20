"""message_category: add job_alert + survey (FR-04 item 6 — filter precision)

Revision ID: 0008
Revises: 0007
Create Date: 2026-06-14 12:00:00.000000

FR-04 item 6 separates **genuine recruiter outreach** from job-THEMED automation that
merely mentions jobs — a job-alert / talent-community digest subscription, and a
feedback / satisfaction survey. The classifier now labels those ``job_alert`` /
``survey`` (``is_recruitment=false``) so the relevance gate excludes them instead of
flooding the pipeline with "Unknown company" conversations. Both are new members of
the persisted ``message_category`` PostgreSQL enum, added here.

``ADD VALUE IF NOT EXISTS`` is idempotent and supported on PostgreSQL 12+ inside a
transaction (the values are only *used* by later statements/migrations, never in this
one). Downgrade is a no-op: PostgreSQL has no ``DROP VALUE`` and the extra labels are
harmless if unused.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the two job-themed-automation categories to the enum type."""
    op.execute("ALTER TYPE message_category ADD VALUE IF NOT EXISTS 'job_alert'")
    op.execute("ALTER TYPE message_category ADD VALUE IF NOT EXISTS 'survey'")


def downgrade() -> None:
    """No-op: PostgreSQL cannot drop an enum value; the labels are harmless if unused."""
    pass
