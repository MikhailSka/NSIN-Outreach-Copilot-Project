"""Integration tests for DELETE /conversations/{id} + the DB cascade (FR-18).

Builds a full conversation graph (message, extraction, brief, draft, flag, stage
event, and a linked import-staging row) in the rolled-back test transaction, deletes
the conversation through the API, and asserts the ``ON DELETE CASCADE`` (migration
0009) removed every child, KEPT the contact, and UNLINKED (did not delete) the
import-staging row. A missing id returns 404.
"""

from datetime import UTC, datetime
from uuid import uuid4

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
)
from shared.db.models.ai_artifacts import Draft, Extraction, Flag, ResearchBrief
from shared.db.models.history import StageEvent
from shared.db.models.imported_email import ImportedEmail
from shared.db.models.pipeline import Contact, Conversation, Message

pytestmark = pytest.mark.asyncio(loop_scope="session")

_CHILDREN = (Message, Extraction, ResearchBrief, Draft, Flag, StageEvent)


async def _child_count(session: AsyncSession, model: type, conversation_id) -> int:
    return await session.scalar(
        select(func.count()).select_from(model).where(
            model.conversation_id == conversation_id
        )
    )


async def test_delete_cascades_children_keeps_contact_unlinks_staging(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    contact = Contact(email="ria@goldbridge.example", name="Ria")
    db_session.add(contact)
    await db_session.flush()

    conv = Conversation(contact_id=contact.id, channel=Channel.email)
    db_session.add(conv)
    await db_session.flush()

    msg = Message(
        conversation_id=conv.id,
        direction=Direction.inbound,
        channel=Channel.email,
        body="Hi Mikhail, a role for you.",
        source=MessageSource.email,
        sent_at=datetime.now(UTC),
    )
    db_session.add(msg)
    await db_session.flush()

    db_session.add_all(
        [
            Extraction(
                conversation_id=conv.id,
                source_message_id=msg.id,
                summary="A role.",
                confidence={},
            ),
            ResearchBrief(
                conversation_id=conv.id, researched_company="Infosys", sources=[]
            ),
            Draft(conversation_id=conv.id, body="Thanks, tell me more."),
            Flag(
                conversation_id=conv.id,
                type=FlagType.goal_fit,
                target="role",
                message="Looks aligned.",
            ),
            StageEvent(conversation_id=conv.id, to_stage=ConversationStage.new),
        ]
    )
    staging = ImportedEmail(
        external_id="thread-del-1",
        from_address="ria@goldbridge.example",
        body="preview",
        received_at=datetime.now(UTC),
        status=ImportStatus.analyzed,
        conversation_id=conv.id,
    )
    db_session.add(staging)
    await db_session.flush()

    conv_id, contact_id, staging_id = conv.id, contact.id, staging.id

    resp = await api_client.delete(f"/conversations/{conv_id}")
    assert resp.status_code == 204

    # Force re-reads so the DB-side cascade (deletes + SET NULL) is reflected, not the
    # session's stale identity map.
    db_session.expire_all()

    assert await db_session.get(Conversation, conv_id) is None
    for model in _CHILDREN:
        assert await _child_count(db_session, model, conv_id) == 0, model.__tablename__

    # Contact is kept (it may own other conversations).
    assert await db_session.get(Contact, contact_id) is not None

    # Import-staging row survives but is unlinked, so a re-sync won't re-import it.
    staging_row = await db_session.get(ImportedEmail, staging_id)
    assert staging_row is not None
    assert staging_row.conversation_id is None


async def test_delete_missing_conversation_returns_404(
    api_client: AsyncClient,
) -> None:
    resp = await api_client.delete(f"/conversations/{uuid4()}")
    assert resp.status_code == 404
