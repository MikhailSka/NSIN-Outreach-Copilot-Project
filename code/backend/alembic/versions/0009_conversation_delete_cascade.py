"""conversation delete cascade (FR-18 — data management & deletion)

Revision ID: 0009
Revises: 0008
Create Date: 2026-06-14 12:30:00.000000

FR-18 introduces deleting a single conversation (and reset-history). Today every FK
is the default ``NO ACTION``, so a delete would be blocked by child rows. This adds
``ON DELETE CASCADE`` to every child of ``conversations`` (messages, drafts, flags,
research_briefs, stage_events, extractions) and to ``extractions.source_message_id``
→ ``messages`` (so cascaded message deletion isn't blocked by its extraction). The
``imported_email`` staging FK becomes ``ON DELETE SET NULL`` so deleting a conversation
keeps the dedup-staging row — a re-sync must not silently re-import a deleted thread
([[FR-11]]). The contact FK is intentionally left ``NO ACTION``: a single delete keeps
the contact (it may own other conversations); reset-history removes contacts explicitly.

Altering a FK's ``ON DELETE`` in PostgreSQL means drop + recreate the constraint.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, constraint name) for the children whose conversation_id → conversations.id
# becomes ON DELETE CASCADE.
_CASCADE_CONV_FKS: tuple[tuple[str, str], ...] = (
    ("messages", "fk_messages_conversation_id_conversations"),
    ("drafts", "fk_drafts_conversation_id_conversations"),
    ("flags", "fk_flags_conversation_id_conversations"),
    ("research_briefs", "fk_research_briefs_conversation_id_conversations"),
    ("stage_events", "fk_stage_events_conversation_id_conversations"),
    ("extractions", "fk_extractions_conversation_id_conversations"),
)


def _recreate_fk(
    table: str,
    name: str,
    ref_table: str,
    local_col: str,
    ondelete: str | None,
) -> None:
    op.drop_constraint(name, table, type_="foreignkey")
    op.create_foreign_key(
        name, table, ref_table, [local_col], ["id"], ondelete=ondelete
    )


def upgrade() -> None:
    """Add ON DELETE CASCADE to conversation children; SET NULL on import staging."""
    for table, name in _CASCADE_CONV_FKS:
        _recreate_fk(table, name, "conversations", "conversation_id", "CASCADE")
    _recreate_fk(
        "extractions",
        "fk_extractions_source_message_id_messages",
        "messages",
        "source_message_id",
        "CASCADE",
    )
    _recreate_fk(
        "imported_email",
        "fk_imported_email_conversation_id_conversations",
        "conversations",
        "conversation_id",
        "SET NULL",
    )


def downgrade() -> None:
    """Revert every FK to the default NO ACTION."""
    for table, name in _CASCADE_CONV_FKS:
        _recreate_fk(table, name, "conversations", "conversation_id", None)
    _recreate_fk(
        "extractions",
        "fk_extractions_source_message_id_messages",
        "messages",
        "source_message_id",
        None,
    )
    _recreate_fk(
        "imported_email",
        "fk_imported_email_conversation_id_conversations",
        "conversations",
        "conversation_id",
        None,
    )
