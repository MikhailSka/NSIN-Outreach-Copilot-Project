"""Inc 2 acceptance tests — the tracking feature's Postgres repositories.

These exercise the hexagonal persistence layer (ADR-003) end-to-end against the
real ``outreach_test`` database via the shared ``db_session`` fixture: each test
runs in a transaction that is rolled back on teardown, so the repos must
``flush`` (not ``commit``) and leave commit/rollback to the caller.

Two invariants are asserted throughout:
- repositories accept and return the **domain dataclasses**, never ORM rows;
- DB-level constraints (unique-when-present email / external_id, verbatim body,
  server-side defaults) hold through the mapping.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.adapters.outbound.postgres.contact_repository import (
    PostgresContactRepository,
)
from features.tracking.adapters.outbound.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from features.tracking.adapters.outbound.postgres.message_repository import (
    PostgresMessageRepository,
)
from features.tracking.adapters.outbound.postgres.stage_event_repository import (
    PostgresStageEventRepository,
)
from features.tracking.domain.models import (
    Contact,
    Conversation,
    Message,
    StageEvent,
)
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)

# Run every test in this module on the session-scoped event loop, matching the
# ``engine``/``db_session`` fixtures (asyncpg connections are loop-bound).
pytestmark = pytest.mark.asyncio(loop_scope="session")

# --------------------------------------------------------------------------- #
# Small builders — keep each test focused on the behaviour under assertion.
# --------------------------------------------------------------------------- #


def _contact(**overrides: object) -> Contact:
    base: dict[str, object] = {
        "name": "Jane Recruiter",
        "recruiter_company": "Acme Talent",
        "email": "jane@acme.example",
        "linkedin_url": "https://linkedin.com/in/jane",
    }
    base.update(overrides)
    return Contact(**base)  # type: ignore[arg-type]


def _conversation(contact_id: object, **overrides: object) -> Conversation:
    base: dict[str, object] = {
        "contact_id": contact_id,
        "hiring_company": "Globex",
        "role_title": "Staff Engineer",
        "channel": Channel.email,
    }
    base.update(overrides)
    return Conversation(**base)  # type: ignore[arg-type]


def _message(conversation_id: object, **overrides: object) -> Message:
    base: dict[str, object] = {
        "conversation_id": conversation_id,
        "direction": Direction.inbound,
        "channel": Channel.email,
        "body": "Hello, are you open to a new role?",
        "source": MessageSource.paste,
        "sent_at": datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return Message(**base)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# ContactRepository
# --------------------------------------------------------------------------- #


async def test_contact_add_then_get_round_trip(db_session: AsyncSession) -> None:
    repo = PostgresContactRepository(db_session)
    saved = await repo.add(_contact())

    assert isinstance(saved, Contact)
    assert saved.id is not None  # server-generated UUID populated on add
    assert saved.created_at is not None
    assert saved.updated_at is not None

    fetched = await repo.get(saved.id)
    assert isinstance(fetched, Contact)
    assert fetched is not None
    assert fetched.id == saved.id
    assert fetched.name == "Jane Recruiter"
    assert fetched.email == "jane@acme.example"


async def test_contact_get_missing_returns_none(db_session: AsyncSession) -> None:
    import uuid

    repo = PostgresContactRepository(db_session)
    assert await repo.get(uuid.uuid4()) is None


async def test_contact_get_by_email(db_session: AsyncSession) -> None:
    repo = PostgresContactRepository(db_session)
    await repo.add(_contact(email="match@acme.example"))

    found = await repo.get_by_email("match@acme.example")
    assert isinstance(found, Contact)
    assert found is not None
    assert found.email == "match@acme.example"

    assert await repo.get_by_email("nobody@nowhere.example") is None


async def test_contact_update(db_session: AsyncSession) -> None:
    repo = PostgresContactRepository(db_session)
    saved = await repo.add(_contact(name="Old Name"))

    from dataclasses import replace

    updated = await repo.update(replace(saved, name="New Name"))
    assert isinstance(updated, Contact)
    assert updated.name == "New Name"

    refetched = await repo.get(saved.id)
    assert refetched is not None
    assert refetched.name == "New Name"


async def test_two_contacts_with_null_email_both_persist(
    db_session: AsyncSession,
) -> None:
    """Unique-when-present: Postgres treats NULLs as distinct, so multiple NULL
    emails are allowed (FR-09 contact / FR-11 match-key)."""
    repo = PostgresContactRepository(db_session)
    a = await repo.add(_contact(name="A", email=None))
    b = await repo.add(_contact(name="B", email=None))

    assert a.id != b.id
    assert a.email is None and b.email is None


async def test_two_contacts_with_same_email_raise_integrity_error(
    db_session: AsyncSession,
) -> None:
    repo = PostgresContactRepository(db_session)
    await repo.add(_contact(email="dup@acme.example"))
    with pytest.raises(IntegrityError):
        await repo.add(_contact(email="dup@acme.example"))


# --------------------------------------------------------------------------- #
# ConversationRepository
# --------------------------------------------------------------------------- #


async def test_conversation_add_then_get(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    repo = PostgresConversationRepository(db_session)

    saved = await repo.add(_conversation(contact.id))
    assert isinstance(saved, Conversation)
    assert saved.id is not None

    fetched = await repo.get(saved.id)
    assert isinstance(fetched, Conversation)
    assert fetched is not None
    assert fetched.contact_id == contact.id
    assert fetched.hiring_company == "Globex"
    assert fetched.role_title == "Staff Engineer"


async def test_conversation_server_defaults_persist(db_session: AsyncSession) -> None:
    """direction=inbound, status=open, stage=new, needs_response=false are
    seeded by server defaults and must come back through the mapping."""
    contact = await PostgresContactRepository(db_session).add(_contact())
    repo = PostgresConversationRepository(db_session)

    saved = await repo.add(_conversation(contact.id))
    assert saved.direction is Direction.inbound
    assert saved.status is ConversationStatus.open
    assert saved.stage is ConversationStage.new
    assert saved.needs_response is False
    assert saved.created_at is not None
    assert saved.updated_at is not None


async def test_conversation_update(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    repo = PostgresConversationRepository(db_session)
    saved = await repo.add(_conversation(contact.id))

    from dataclasses import replace

    updated = await repo.update(
        replace(saved, needs_response=True, stage=ConversationStage.replied)
    )
    assert updated.needs_response is True
    assert updated.stage is ConversationStage.replied

    refetched = await repo.get(saved.id)
    assert refetched is not None
    assert refetched.needs_response is True
    assert refetched.stage is ConversationStage.replied


async def test_conversation_list_by_contact(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    other = await PostgresContactRepository(db_session).add(_contact(email=None))
    repo = PostgresConversationRepository(db_session)

    c1 = await repo.add(_conversation(contact.id, role_title="Role 1"))
    c2 = await repo.add(_conversation(contact.id, role_title="Role 2"))
    await repo.add(_conversation(other.id, role_title="Other"))

    rows = await repo.list_by_contact(contact.id)
    assert all(isinstance(c, Conversation) for c in rows)
    assert {c.id for c in rows} == {c1.id, c2.id}


# --------------------------------------------------------------------------- #
# MessageRepository
# --------------------------------------------------------------------------- #


async def test_message_body_stored_verbatim(db_session: AsyncSession) -> None:
    """FR-09: bodies are stored verbatim — exact multi-line content round-trips."""
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    body = (
        "Hi Mikhail,\n\n"
        "We have a   role with  odd   spacing.\n"
        "\tTabbed line.\n"
        "Line with trailing space \n"
        "Unicode: café — naïve — 日本語\n"
    )
    saved = await repo.add(_message(conv.id, body=body))
    assert isinstance(saved, Message)

    fetched = await repo.get_by_external_id(saved.external_id) if saved.external_id else None
    # fetch by id round-trip via list (no get-by-id on this repo)
    rows = await repo.list_by_conversation(conv.id)
    assert rows[0].body == body, "message body must be byte-for-byte verbatim"
    assert fetched is None  # external_id was None in this case


async def test_message_get_by_external_id(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    await repo.add(_message(conv.id, external_id="ext-123"))
    found = await repo.get_by_external_id("ext-123")
    assert isinstance(found, Message)
    assert found is not None
    assert found.external_id == "ext-123"

    assert await repo.get_by_external_id("missing") is None


async def test_message_duplicate_external_id_raises(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    await repo.add(_message(conv.id, external_id="dup-ext"))
    with pytest.raises(IntegrityError):
        await repo.add(_message(conv.id, external_id="dup-ext"))


async def test_message_multiple_null_external_ids_allowed(
    db_session: AsyncSession,
) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    a = await repo.add(_message(conv.id, external_id=None))
    b = await repo.add(_message(conv.id, external_id=None))
    assert a.id != b.id


async def test_message_list_by_conversation_ordered_by_sent_at(
    db_session: AsyncSession,
) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    t0 = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
    # insert out of chronological order
    await repo.add(_message(conv.id, body="second", sent_at=t0 + timedelta(hours=2)))
    await repo.add(_message(conv.id, body="first", sent_at=t0))
    await repo.add(_message(conv.id, body="third", sent_at=t0 + timedelta(hours=5)))

    rows = await repo.list_by_conversation(conv.id)
    assert [m.body for m in rows] == ["first", "second", "third"]
    assert all(isinstance(m, Message) for m in rows)


async def test_message_latest_for_conversation(db_session: AsyncSession) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)

    t0 = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
    await repo.add(_message(conv.id, body="older", sent_at=t0))
    await repo.add(_message(conv.id, body="newest", sent_at=t0 + timedelta(days=1)))

    latest = await repo.latest_for_conversation(conv.id)
    assert isinstance(latest, Message)
    assert latest is not None
    assert latest.body == "newest"


async def test_message_latest_for_empty_conversation_is_none(
    db_session: AsyncSession,
) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresMessageRepository(db_session)
    assert await repo.latest_for_conversation(conv.id) is None


async def test_message_with_null_conversation_id_persists(
    db_session: AsyncSession,
) -> None:
    """FR-04 not-relevant bucket: a message may have NULL conversation_id."""
    repo = PostgresMessageRepository(db_session)
    saved = await repo.add(_message(None, body="unrouted", source=MessageSource.email))
    assert isinstance(saved, Message)
    assert saved.id is not None
    assert saved.conversation_id is None


# --------------------------------------------------------------------------- #
# StageEventRepository
# --------------------------------------------------------------------------- #


async def test_stage_event_add_and_list_ordered_by_at(
    db_session: AsyncSession,
) -> None:
    contact = await PostgresContactRepository(db_session).add(_contact())
    conv = await PostgresConversationRepository(db_session).add(_conversation(contact.id))
    repo = PostgresStageEventRepository(db_session)

    t0 = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
    # first transition has from_stage=None (initial entry into the funnel)
    e1 = await repo.add(
        StageEvent(
            conversation_id=conv.id,
            from_stage=None,
            to_stage=ConversationStage.new,
            at=t0,
        )
    )
    assert isinstance(e1, StageEvent)
    assert e1.id is not None  # BIGINT identity populated on add
    assert e1.from_stage is None

    await repo.add(
        StageEvent(
            conversation_id=conv.id,
            from_stage=ConversationStage.new,
            to_stage=ConversationStage.researching,
            at=t0 + timedelta(hours=1),
        )
    )
    await repo.add(
        StageEvent(
            conversation_id=conv.id,
            from_stage=ConversationStage.researching,
            to_stage=ConversationStage.replied,
            at=t0 + timedelta(hours=2),
        )
    )

    rows = await repo.list_by_conversation(conv.id)
    assert all(isinstance(e, StageEvent) for e in rows)
    assert [e.to_stage for e in rows] == [
        ConversationStage.new,
        ConversationStage.researching,
        ConversationStage.replied,
    ]
