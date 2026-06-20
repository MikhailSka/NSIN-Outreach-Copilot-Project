"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-05-31 16:50:14.813768

Creates the full Outreach Copilot data model (ADR-005): the pgcrypto extension
(for gen_random_uuid()), all 16 enum types, 10 tables, and every named index.

Enum types are created explicitly ONCE up front (and dropped in downgrade)
because several are shared by multiple tables (channel, direction,
conversation_stage). Inline column definitions therefore use create_type=False
to avoid duplicate CREATE TYPE statements.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- Enum types (created once, referenced with create_type=False) ----------
channel = postgresql.ENUM("email", "linkedin", "other", name="channel", create_type=False)
direction = postgresql.ENUM("inbound", "outbound", name="direction", create_type=False)
conversation_status = postgresql.ENUM(
    "open", "snoozed", "closed", name="conversation_status", create_type=False
)
conversation_stage = postgresql.ENUM(
    "new",
    "researching",
    "replied",
    "in_conversation",
    "interview",
    "offer",
    "closed",
    name="conversation_stage",
    create_type=False,
)
conversation_outcome = postgresql.ENUM(
    "won", "lost", name="conversation_outcome", create_type=False
)
message_source = postgresql.ENUM(
    "email", "paste", "import", "manual", name="message_source", create_type=False
)
message_category = postgresql.ENUM(
    "recruitment",
    "invoice",
    "marketplace",
    "newsletter",
    "sales",
    "personal",
    "other",
    name="message_category",
    create_type=False,
)
seniority = postgresql.ENUM(
    "junior", "mid", "senior", "lead", "exec", name="seniority", create_type=False
)
employment_type = postgresql.ENUM(
    "perm", "contract", "b2b", "other", name="employment_type", create_type=False
)
remote_mode = postgresql.ENUM(
    "onsite", "hybrid", "remote", name="remote_mode", create_type=False
)
outreach_intent = postgresql.ENUM(
    "new_role", "follow_up", "screening", "other", name="outreach_intent", create_type=False
)
draft_tone = postgresql.ENUM(
    "warm_professional", "formal", "casual", name="draft_tone", create_type=False
)
flag_type = postgresql.ENUM(
    "goal_fit", "profile_gap", "low_confidence", "ambiguous", name="flag_type", create_type=False
)
flag_verdict = postgresql.ENUM(
    "on_target", "below_target", "off_target", name="flag_verdict", create_type=False
)
flag_severity = postgresql.ENUM("info", "warn", name="flag_severity", create_type=False)
profile_format = postgresql.ENUM("pdf", "docx", "md", name="profile_format", create_type=False)

ALL_ENUMS = (
    channel,
    direction,
    conversation_status,
    conversation_stage,
    conversation_outcome,
    message_source,
    message_category,
    seniority,
    employment_type,
    remote_mode,
    outreach_intent,
    draft_tone,
    flag_type,
    flag_verdict,
    flag_severity,
    profile_format,
)


def upgrade() -> None:
    """Upgrade schema."""
    # gen_random_uuid() (used by every UUID PK default) ships in pgcrypto.
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    bind = op.get_bind()
    for enum_type in ALL_ENUMS:
        enum_type.create(bind, checkfirst=True)

    op.create_table(
        "contacts",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("recruiter_company", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("linkedin_url", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contacts")),
    )
    op.create_index("uniq_contacts_email", "contacts", ["email"], unique=True)

    op.create_table(
        "goals",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("target_roles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("avoid_roles", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("priorities", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("deal_breakers", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "allow_strategic_exceptions",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goals")),
    )

    op.create_table(
        "profiles",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("format", profile_format, nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "parsed_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profiles")),
    )
    op.create_index("ix_profiles_is_active", "profiles", ["is_active"], unique=False)

    op.create_table(
        "conversations",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("contact_id", sa.UUID(), nullable=False),
        sa.Column("hiring_company", sa.String(length=255), nullable=True),
        sa.Column("role_title", sa.String(length=255), nullable=True),
        sa.Column("channel", channel, nullable=False),
        sa.Column("direction", direction, server_default="inbound", nullable=False),
        sa.Column("status", conversation_status, server_default="open", nullable=False),
        sa.Column("stage", conversation_stage, server_default="new", nullable=False),
        sa.Column("outcome", conversation_outcome, nullable=True),
        sa.Column(
            "needs_response", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("next_action", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], name=op.f("fk_conversations_contact_id_contacts")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index(
        "idx_conv_status_needs", "conversations", ["status", "needs_response"], unique=False
    )
    op.create_index(
        "ix_conversations_contact_id", "conversations", ["contact_id"], unique=False
    )
    op.create_index(
        "ix_conversations_direction", "conversations", ["direction"], unique=False
    )
    op.create_index("ix_conversations_stage", "conversations", ["stage"], unique=False)
    op.create_index(
        "ix_conversations_updated_at", "conversations", ["updated_at"], unique=False
    )

    op.create_table(
        "drafts",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("tone", draft_tone, server_default="warm_professional", nullable=False),
        sa.Column(
            "length_target", sa.Integer(), server_default=sa.text("150"), nullable=False
        ),
        sa.Column("included_points", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("edited_body", sa.Text(), nullable=True),
        sa.Column(
            "edited_by_user", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "generated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_drafts_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
    )
    op.create_index(
        "idx_draft_current", "drafts", ["conversation_id", "is_current"], unique=False
    )
    op.create_index("ix_drafts_conversation_id", "drafts", ["conversation_id"], unique=False)

    op.create_table(
        "flags",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("type", flag_type, nullable=False),
        sa.Column("verdict", flag_verdict, nullable=True),
        sa.Column("target", sa.String(length=255), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("severity", flag_severity, server_default="info", nullable=False),
        sa.Column("user_note", sa.Text(), nullable=True),
        sa.Column(
            "dismissed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_flags_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_flags")),
    )
    op.create_index(
        "idx_flag_conv_type", "flags", ["conversation_id", "type"], unique=False
    )
    op.create_index("ix_flags_conversation_id", "flags", ["conversation_id"], unique=False)

    op.create_table(
        "messages",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        # NULL = skipped/not-relevant bucket (FR-04).
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column("direction", direction, nullable=False),
        sa.Column("channel", channel, nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source", message_source, nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("sent_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "ingested_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_recruitment", sa.Boolean(), nullable=True),
        sa.Column("category", message_category, nullable=True),
        sa.Column("classification_confidence", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("classified_by", sa.String(length=120), nullable=True),
        sa.Column(
            "processed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_messages_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
    )
    op.create_index(
        "idx_msg_thread_order", "messages", ["conversation_id", "sent_at"], unique=False
    )
    op.create_index(
        "ix_messages_conversation_id", "messages", ["conversation_id"], unique=False
    )
    op.create_index(
        "ix_messages_is_recruitment", "messages", ["is_recruitment"], unique=False
    )
    op.create_index("uniq_msg_external", "messages", ["external_id"], unique=True)

    op.create_table(
        "research_briefs",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("researched_company", sa.String(length=255), nullable=False),
        sa.Column("company_summary", sa.Text(), nullable=True),
        sa.Column("company_size", sa.String(length=120), nullable=True),
        sa.Column("news", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position_source_url", sa.String(length=512), nullable=True),
        sa.Column(
            "position_requirements", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "position_responsibilities",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("relevance_notes", sa.Text(), nullable=True),
        sa.Column("fit_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "generated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_research_briefs_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_briefs")),
        sa.UniqueConstraint("conversation_id", name="uq_research_briefs_conversation_id"),
    )

    op.create_table(
        "stage_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("from_stage", conversation_stage, nullable=True),
        sa.Column("to_stage", conversation_stage, nullable=False),
        sa.Column(
            "at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_stage_events_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stage_events")),
    )
    op.create_index(
        "idx_stage_events_seq", "stage_events", ["conversation_id", "at"], unique=False
    )
    op.create_index(
        "ix_stage_events_conversation_id", "stage_events", ["conversation_id"], unique=False
    )

    op.create_table(
        "extractions",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("source_message_id", sa.UUID(), nullable=True),
        sa.Column("hiring_company", sa.String(length=255), nullable=True),
        sa.Column("recruiter_company", sa.String(length=255), nullable=True),
        sa.Column("is_via_agency", sa.Boolean(), nullable=True),
        sa.Column("role_title", sa.String(length=255), nullable=True),
        sa.Column("recruiter_name", sa.String(length=255), nullable=True),
        sa.Column("seniority", seniority, nullable=True),
        sa.Column("employment_type", employment_type, nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("remote", remote_mode, nullable=True),
        sa.Column("compensation", sa.String(length=255), nullable=True),
        sa.Column("tech_stack", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("key_points", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("job_url", sa.String(length=512), nullable=True),
        sa.Column("intent", outreach_intent, nullable=True),
        sa.Column("summary", sa.String(length=280), nullable=False),
        sa.Column("confidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "edited_by_user", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_extractions_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["messages.id"],
            name=op.f("fk_extractions_source_message_id_messages"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_extractions")),
        sa.UniqueConstraint("conversation_id", name="uq_extractions_conversation_id"),
    )
    op.create_index(
        "ix_extractions_source_message_id", "extractions", ["source_message_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_extractions_source_message_id", table_name="extractions")
    op.drop_table("extractions")
    op.drop_index("ix_stage_events_conversation_id", table_name="stage_events")
    op.drop_index("idx_stage_events_seq", table_name="stage_events")
    op.drop_table("stage_events")
    op.drop_table("research_briefs")
    op.drop_index("uniq_msg_external", table_name="messages")
    op.drop_index("ix_messages_is_recruitment", table_name="messages")
    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_index("idx_msg_thread_order", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_flags_conversation_id", table_name="flags")
    op.drop_index("idx_flag_conv_type", table_name="flags")
    op.drop_table("flags")
    op.drop_index("ix_drafts_conversation_id", table_name="drafts")
    op.drop_index("idx_draft_current", table_name="drafts")
    op.drop_table("drafts")
    op.drop_index("ix_conversations_updated_at", table_name="conversations")
    op.drop_index("ix_conversations_stage", table_name="conversations")
    op.drop_index("ix_conversations_direction", table_name="conversations")
    op.drop_index("ix_conversations_contact_id", table_name="conversations")
    op.drop_index("idx_conv_status_needs", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index("ix_profiles_is_active", table_name="profiles")
    op.drop_table("profiles")
    op.drop_table("goals")
    op.drop_index("uniq_contacts_email", table_name="contacts")
    op.drop_table("contacts")

    bind = op.get_bind()
    for enum_type in reversed(ALL_ENUMS):
        enum_type.drop(bind, checkfirst=True)
