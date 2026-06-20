"""Inc 1 — proves ``alembic upgrade head`` applies cleanly to a FRESH database.

A throwaway ``outreach_migrationtest`` database is dropped and recreated, then
Alembic is run against it with ``DATABASE_URL`` pointed at it. We assert the
command exits 0 and that the resulting schema (introspected) contains exactly the
same table set as ``Base.metadata`` — i.e. the migration and the ORM agree.
"""

import os
import subprocess
import sys

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

# Register all tables on the metadata.
import shared.db.models  # noqa: F401
from app.settings import get_settings
from shared.db.base import Base

SCRATCH_DB_NAME = "outreach_migrationtest"


def _url_for(db_name: str) -> str:
    return (
        make_url(get_settings().database_url)
        .set(database=db_name)
        .render_as_string(hide_password=False)
    )


async def _recreate_scratch_db() -> None:
    admin = create_async_engine(_url_for("outreach"), isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as conn:
            # Terminate stragglers, then drop+create for a guaranteed-clean slate.
            await conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": SCRATCH_DB_NAME},
            )
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB_NAME}"'))
            await conn.execute(text(f'CREATE DATABASE "{SCRATCH_DB_NAME}"'))
    finally:
        await admin.dispose()


async def _table_names(db_name: str) -> set[str]:
    eng = create_async_engine(_url_for(db_name))
    try:
        async with eng.connect() as conn:
            from sqlalchemy import inspect

            names = await conn.run_sync(lambda c: inspect(c).get_table_names())
        return set(names)
    finally:
        await eng.dispose()


async def test_alembic_upgrade_head_on_fresh_db() -> None:
    await _recreate_scratch_db()

    env = dict(os.environ)
    env["DATABASE_URL"] = _url_for(SCRATCH_DB_NAME)

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"alembic upgrade head failed (rc={result.returncode}).\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    migrated = await _table_names(SCRATCH_DB_NAME)
    # alembic_version is created by Alembic itself; ignore it in the comparison.
    migrated.discard("alembic_version")

    expected = set(Base.metadata.tables.keys())
    assert migrated == expected, (
        f"Migration schema differs from Base.metadata.\n"
        f"Only in migration: {sorted(migrated - expected)}\n"
        f"Only in metadata: {sorted(expected - migrated)}"
    )
