"""Integration tests for POST /settings/reset-history (FR-18, op 2).

Seeds a full graph in the rolled-back test transaction — a saved profile + goals, an
``app_settings`` row carrying a stored key + Gmail token + poll cursor, and a couple
of conversations with children (message, extraction, brief, draft, flag, stage event)
plus contacts and staged ``imported_email`` rows — then calls reset through the API
and asserts:

- ALL conversations (and their cascaded children), contacts, and staged imports are
  gone;
- the profile, goals, and the ``app_settings`` row (provider/model, stored key,
  Gmail token) REMAIN; only ``gmail_poll_cursor`` is cleared to NULL;
- ``GET /settings`` then reports ``gmail_connected=true`` (token kept) but
  ``gmail_backfilled=false`` (cursor cleared) — the import-history prompt is back.
"""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.enums import (
    Channel,
    ConversationStage,
    Direction,
    FlagType,
    ImportStatus,
    MessageSource,
    ProfileFormat,
)
from shared.db.models.ai_artifacts import Draft, Extraction, Flag, ResearchBrief
from shared.db.models.app_settings import AppSettings
from shared.db.models.history import StageEvent
from shared.db.models.imported_email import ImportedEmail
from shared.db.models.pipeline import Contact, Conversation, Message
from shared.db.models.profile_and_goals import Goal, Profile

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def _seed_full_graph(session: AsyncSession) -> AppSettings:
    """Profile + goals + settings(row w/ key+token+cursor) + 2 conversations w/ children
    + contacts + staged imports. Returns the persisted settings row for later assertions."""
    # Identity & config that reset MUST preserve.
    session.add(
        Profile(
            filename="cv.pdf",
            format=ProfileFormat.pdf,
            raw_text="Mikhail — Business Solutions Architect.",
        )
    )
    session.add(Goal(target_roles=["Solutions Architect"]))
    settings = AppSettings(
        llm_provider="gemini",
        llm_model="gemini-1.5-flash",
        gemini_api_key="g-secret",
        gmail_token='{"token": "keep-me", "refresh_token": "r"}',
        gmail_poll_cursor="1700000000",
    )
    session.add(settings)
    await session.flush()

    # Two contacts, each owning a conversation; the first conversation has a full
    # child graph and a linked staging row.
    ria = Contact(email="ria@goldbridge.example", name="Ria")
    tom = Contact(email="tom@acme.example", name="Tom")
    session.add_all([ria, tom])
    await session.flush()

    conv1 = Conversation(contact_id=ria.id, channel=Channel.email)
    conv2 = Conversation(contact_id=tom.id, channel=Channel.email)
    session.add_all([conv1, conv2])
    await session.flush()

    msg = Message(
        conversation_id=conv1.id,
        direction=Direction.inbound,
        channel=Channel.email,
        body="Hi Mikhail, a role for you.",
        source=MessageSource.email,
        sent_at=datetime.now(UTC),
    )
    session.add(msg)
    await session.flush()

    session.add_all(
        [
            Extraction(
                conversation_id=conv1.id,
                source_message_id=msg.id,
                summary="A role.",
                confidence={},
            ),
            ResearchBrief(
                conversation_id=conv1.id, researched_company="Infosys", sources=[]
            ),
            Draft(conversation_id=conv1.id, body="Thanks, tell me more."),
            Flag(
                conversation_id=conv1.id,
                type=FlagType.goal_fit,
                target="role",
                message="Looks aligned.",
            ),
            StageEvent(conversation_id=conv1.id, to_stage=ConversationStage.new),
        ]
    )
    session.add_all(
        [
            ImportedEmail(
                external_id="thread-reset-1",
                from_address="ria@goldbridge.example",
                body="preview",
                received_at=datetime.now(UTC),
                status=ImportStatus.analyzed,
                conversation_id=conv1.id,
            ),
            ImportedEmail(
                external_id="thread-reset-2",
                from_address="tom@acme.example",
                body="preview2",
                received_at=datetime.now(UTC),
                status=ImportStatus.pending,
            ),
        ]
    )
    await session.flush()
    return settings


_CHILDREN = (Message, Extraction, ResearchBrief, Draft, Flag, StageEvent)


async def test_reset_wipes_data_preserves_identity_and_config(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    settings = await _seed_full_graph(db_session)
    settings_id = settings.id

    resp = await api_client.post("/settings/reset-history")
    assert resp.status_code == 200
    counts = resp.json()
    assert counts["conversations"] == 2
    assert counts["contacts"] == 2
    assert counts["imported_emails"] == 2

    # Re-read so the bulk deletes + cursor update are reflected, not stale identity map.
    db_session.expire_all()

    # Wiped: conversations, their children, contacts, staged imports.
    assert await _count(db_session, Conversation) == 0
    assert await _count(db_session, Contact) == 0
    assert await _count(db_session, ImportedEmail) == 0
    for model in _CHILDREN:
        assert await _count(db_session, model) == 0, model.__tablename__

    # Preserved: profile + goals.
    assert await _count(db_session, Profile) == 1
    assert await _count(db_session, Goal) == 1

    # Preserved: the settings row, its provider/model, stored key, and Gmail token —
    # only the poll cursor was cleared.
    row = await db_session.get(AppSettings, settings_id)
    assert row is not None
    assert row.llm_provider == "gemini"
    assert row.llm_model == "gemini-1.5-flash"
    assert row.gemini_api_key == "g-secret"
    assert row.gmail_token == '{"token": "keep-me", "refresh_token": "r"}'
    assert row.gmail_poll_cursor is None


async def test_reset_then_get_settings_connected_but_not_backfilled(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_full_graph(db_session)

    await api_client.post("/settings/reset-history")

    data = (await api_client.get("/settings")).json()
    # Token kept → still connected; cursor cleared → backfill prompt returns.
    assert data["gmail_connected"] is True
    assert data["gmail_backfilled"] is False
    # The stored key also survives the reset.
    assert data["gemini_key_set"] is True


async def test_reset_on_empty_install_is_noop(api_client: AsyncClient) -> None:
    # No seed: reset returns zero counts and does not error.
    resp = await api_client.post("/settings/reset-history")
    assert resp.status_code == 200
    counts = resp.json()
    assert counts == {"conversations": 0, "contacts": 0, "imported_emails": 0}
