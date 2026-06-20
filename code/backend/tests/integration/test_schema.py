"""Inc 1 acceptance test — validates the live database schema by INTROSPECTION.

These checks deliberately query ``information_schema`` / ``pg_*`` and SQLAlchemy
``inspect`` against the real database rather than reading the model classes, so a
mismatch between the ORM and the actual migrated schema is caught.
"""

import sqlalchemy as sa
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine

EXPECTED_TABLES = {
    "profiles",
    "goals",
    "contacts",
    "conversations",
    "messages",
    "extractions",
    "research_briefs",
    "drafts",
    "flags",
    "stage_events",
}

EXPECTED_INDEXES = {
    "uniq_contacts_email",
    "idx_conv_status_needs",
    "idx_msg_thread_order",
    "uniq_msg_external",
    "idx_draft_current",
    "idx_flag_conv_type",
    "idx_stage_events_seq",
}

EXPECTED_ENUM_TYPES = {
    "channel",
    "direction",
    "conversation_status",
    "conversation_stage",
    "conversation_outcome",
    "message_source",
    "message_category",
    "seniority",
    "employment_type",
    "remote_mode",
    "outreach_intent",
    "draft_tone",
    "flag_type",
    "flag_verdict",
    "flag_severity",
    "profile_format",
}


async def test_all_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        table_names = await conn.run_sync(lambda c: inspect(c).get_table_names())
    present = set(table_names)
    missing = EXPECTED_TABLES - present
    assert not missing, f"Missing tables: {sorted(missing)}"


async def test_messages_conversation_id_is_nullable(engine: AsyncEngine) -> None:
    """FR-04: skipped/not-relevant mail lives in a bucket with NULL conversation_id."""
    async with engine.connect() as conn:
        columns = await conn.run_sync(
            lambda c: inspect(c).get_columns("messages")
        )
    by_name = {col["name"]: col for col in columns}
    assert "conversation_id" in by_name, "messages.conversation_id is absent"
    assert by_name["conversation_id"]["nullable"] is True, (
        "messages.conversation_id must be NULLABLE (FR-04 not-relevant bucket)"
    )


async def test_stage_events_id_is_bigint_identity(engine: AsyncEngine) -> None:
    """stage_events.id must be a BIGINT identity column, not a UUID."""
    async with engine.connect() as conn:
        columns = await conn.run_sync(lambda c: inspect(c).get_columns("stage_events"))
        # information_schema view of the identity attribute
        identity_row = await conn.execute(
            text(
                """
                SELECT data_type, is_identity
                FROM information_schema.columns
                WHERE table_name = 'stage_events' AND column_name = 'id'
                """
            )
        )
        data_type, is_identity = identity_row.one()

    by_name = {col["name"]: col for col in columns}
    assert "id" in by_name, "stage_events.id is absent"
    assert isinstance(by_name["id"]["type"], sa.BigInteger), (
        f"stage_events.id should be BIGINT, got {by_name['id']['type']!r}"
    )
    assert data_type == "bigint", f"stage_events.id data_type is {data_type!r}, expected 'bigint'"
    assert is_identity == "YES", "stage_events.id must be an IDENTITY column"


async def test_named_indexes_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
        )
        index_names = {r[0] for r in rows}
    missing = EXPECTED_INDEXES - index_names
    assert not missing, f"Missing named indexes: {sorted(missing)}"


async def test_unique_indexes_are_unique(engine: AsyncEngine) -> None:
    """The 'unique-when-present' indexes must actually be UNIQUE."""
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                """
                SELECT i.relname AS index_name, ix.indisunique AS is_unique
                FROM pg_class t
                JOIN pg_index ix ON t.oid = ix.indrelid
                JOIN pg_class i ON i.oid = ix.indexrelid
                JOIN pg_namespace n ON n.oid = t.relnamespace
                WHERE n.nspname = 'public'
                """
            )
        )
        unique_by_name = {r[0]: r[1] for r in rows}
    for name in ("uniq_contacts_email", "uniq_msg_external"):
        assert unique_by_name.get(name) is True, f"{name} must be a UNIQUE index"


async def test_enum_types_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                """
                SELECT t.typname
                FROM pg_type t
                JOIN pg_namespace n ON n.oid = t.typnamespace
                WHERE t.typtype = 'e' AND n.nspname = 'public'
                """
            )
        )
        enum_types = {r[0] for r in rows}
    missing = EXPECTED_ENUM_TYPES - enum_types
    assert not missing, f"Missing PG enum types: {sorted(missing)}"


async def test_message_category_enum_values(engine: AsyncEngine) -> None:
    """Spot-check that enum *values* match the DBML, not just the type name."""
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                """
                SELECT e.enumlabel
                FROM pg_enum e
                JOIN pg_type t ON t.oid = e.enumtypid
                WHERE t.typname = 'message_category'
                ORDER BY e.enumsortorder
                """
            )
        )
        values = [r[0] for r in rows]
    assert values == [
        "recruitment",
        # FR-04 item 6: job-themed automation buckets (created in Python-enum order).
        "job_alert",
        "survey",
        "invoice",
        "marketplace",
        "newsletter",
        "sales",
        "personal",
        "other",
    ]
