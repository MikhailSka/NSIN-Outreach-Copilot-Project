"""Integration test fixtures for the persistence layer (Inc 1).

These fixtures stand up a SEPARATE ``outreach_test`` database derived from
``settings.database_url`` so integration tests never touch the dev/runtime
``outreach`` database. Later increments reuse the ``engine`` and ``db_session``
fixtures defined here.

Isolation model:
- ``engine`` (session scope) ensures the test database exists and that the
  full ``Base.metadata`` schema is created in it once per test session.
- ``db_session`` (function scope) hands each test an ``AsyncSession`` bound to
  an outer transaction that is rolled back on teardown, so writes from one test
  never leak into another.
"""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import NullPool
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Import the models package so every table is registered on Base.metadata.
import shared.db.models  # noqa: F401
from app.settings import get_settings
from shared.db.base import Base

TEST_DB_NAME = "outreach_test"


def _test_database_url() -> str:
    """Derive the test DB URL by swapping the database name to ``outreach_test``."""
    return make_url(get_settings().database_url).set(database=TEST_DB_NAME).render_as_string(
        hide_password=False
    )


def _admin_database_url() -> str:
    """A URL pointing at the default ``outreach`` database, used (with AUTOCOMMIT)
    to issue CREATE DATABASE for the test database."""
    return (
        make_url(get_settings().database_url)
        .set(database="outreach")
        .render_as_string(hide_password=False)
    )


async def _ensure_test_database_exists() -> None:
    """CREATE DATABASE outreach_test if it does not already exist.

    CREATE DATABASE cannot run inside a transaction block, so we connect to the
    default database with an AUTOCOMMIT engine.
    """
    admin_engine = create_async_engine(_admin_database_url(), isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as conn:
            from sqlalchemy import text

            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": TEST_DB_NAME},
            )
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    finally:
        await admin_engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    """Session-scoped async engine bound to the test database with the full
    schema created. pgcrypto is enabled so ``gen_random_uuid()`` defaults work."""
    await _ensure_test_database_exists()

    # NullPool: never reuse an asyncpg connection across the per-test event loop
    # boundary (avoids "another operation is in progress").
    test_engine = create_async_engine(_test_database_url(), poolclass=NullPool)
    async with test_engine.begin() as conn:
        from sqlalchemy import text

        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
        # Rebuild the schema from scratch each session: create_all alone won't add a
        # newly-added model column to an already-existing table, so a persistent
        # outreach_test DB would otherwise drift behind the models (and fail with
        # "column ... does not exist" the first run after a column is added).
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    yield test_engine

    await test_engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Function-scoped session wrapped in a transaction that is rolled back after
    the test, giving every test a clean, isolated view of the schema.

    ``loop_scope="session"`` pins this fixture (and the test consuming it) to the
    same event loop as the session-scoped ``engine``. Without it, a function-scoped
    fixture runs on a per-test loop while the engine's asyncpg connections were
    created on the session loop, raising "attached to a different loop". Scope
    stays function-level, so each test still gets a fresh, rolled-back transaction.
    """
    connection = await engine.connect()
    transaction = await connection.begin()
    maker = async_sessionmaker(bind=connection, expire_on_commit=False)
    session = maker()
    try:
        yield session
    finally:
        await session.close()
        if transaction.is_active:
            await transaction.rollback()
        await connection.close()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Expose the derived test DB URL (used by the migration test)."""
    return _test_database_url()


@pytest_asyncio.fixture(loop_scope="session")
async def api_client(db_session: AsyncSession) -> AsyncIterator["AsyncClient"]:
    """HTTP test client for the API integration tests.

    Overrides ``shared.db.engine.get_session`` so every request in this client
    runs inside the same rolled-back transaction as the test's ``db_session``.
    The override yields the session directly (no commit) so writes are rolled
    back on test teardown just like repository-level integration tests.

    It ALSO installs safe-default fakes for the two pipeline seams
    (``get_llm_provider`` → ``FakeLLM()``, ``get_web_research`` → ``FakeWebResearch()``)
    so any synchronous run never touches a live model or the network in ANY test, and
    it stubs the ADR-006 background scheduler (``orchestrator…router.schedule_pipeline``)
    with a NO-OP that returns an already-completed task. The real scheduler opens its
    OWN fresh session (a background task must not borrow the request one), which a
    rolled-back test transaction can't observe, and would spawn a detached task per
    ``POST /messages``; the no-op keeps intake-only tests fast and side-effect-free while
    still returning 201 + the conversation (now marked ``"analyzing"``). A test that
    needs the pipeline to actually run patches ``schedule_pipeline`` itself (via
    ``monkeypatch``) to run the orchestrator on the test's session and awaits it.

    Imports are deferred to avoid import cycles during collection.
    """
    import asyncio  # noqa: PLC0415

    from httpx import ASGITransport, AsyncClient  # noqa: PLC0415

    import orchestrator.adapters.inbound.http.router as _pipeline_router  # noqa: PLC0415
    import shared.db.engine as _engine_mod  # noqa: PLC0415
    from app.composition import get_llm_provider, get_web_research  # noqa: PLC0415
    from app.main import app  # noqa: PLC0415
    from shared.llm.adapters.fake import FakeLLM  # noqa: PLC0415
    from tests.fakes.research_fakes import FakeWebResearch  # noqa: PLC0415

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    _original_schedule = _pipeline_router.schedule_pipeline

    def _noop_schedule(_conversation_id: object) -> "asyncio.Task[None]":
        async def _done() -> None:
            return None

        return asyncio.create_task(_done())

    app.dependency_overrides[_engine_mod.get_session] = _override_get_session
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM()
    app.dependency_overrides[get_web_research] = lambda: FakeWebResearch()
    _pipeline_router.schedule_pipeline = _noop_schedule
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    _pipeline_router.schedule_pipeline = _original_schedule
    app.dependency_overrides.pop(_engine_mod.get_session, None)
    app.dependency_overrides.pop(get_llm_provider, None)
    app.dependency_overrides.pop(get_web_research, None)
