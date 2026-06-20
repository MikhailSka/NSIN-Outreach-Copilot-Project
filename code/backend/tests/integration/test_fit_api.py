"""Integration tests for the FR-08 fit/gap/confidence flags API.

Uses the ``api_client`` + ``db_session`` fixtures from conftest; every test
runs inside a rolled-back transaction.

Scenarios:
- GET /conversations/{id}/flags → 200 with the persisted flag list.
- GET /conversations/{id}/flags → empty list when no flags exist (not 404).
- PATCH /flags/{flag_id} with {"dismissed": true} → dismissed reflected on
  subsequent GET.
- PATCH /flags/{flag_id} with user_note persists the note.
- PATCH /flags/{flag_id} with unknown flag_id → 404.
- Postgres repo replace_all round-trip: old flags are deleted, new ones inserted.
- Postgres repo get / update round-trip.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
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
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact
from shared.db.enums import Channel, Direction, FlagSeverity, FlagType, FlagVerdict, MessageSource

# Production modules — do NOT exist yet (RED phase).
from features.fit.adapters.outbound.postgres.flag_repository import (
    PostgresFlagRepository,
)
from features.fit.domain.models import Flag

pytestmark = pytest.mark.asyncio(loop_scope="session")

_NOW = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _seed_conversation(session: AsyncSession) -> str:
    """Create a conversation via real use-case. Returns UUID as string."""
    contacts = PostgresContactRepository(session)
    conversations = PostgresConversationRepository(session)
    messages = PostgresMessageRepository(session)
    stage_events = PostgresStageEventRepository(session)
    uc = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    conv = await uc.execute(
        contact=Contact(name="Test Recruiter", email=None),
        channel=Channel.email,
        body="Hi, we have a senior Python role.",
        sent_at=_NOW,
        source=MessageSource.paste,
        direction=Direction.inbound,
        hiring_company="Acme Corp",
        role_title="Senior Python Developer",
    )
    return str(conv.id)


def _make_flag(conversation_id: UUID, *, type_: FlagType = FlagType.goal_fit) -> Flag:
    return Flag(
        conversation_id=conversation_id,
        type=type_,
        target="Senior Python Developer",
        message="Role matches your target.",
        severity=FlagSeverity.info,
        verdict=FlagVerdict.on_target,
    )


async def _seed_flags(
    session: AsyncSession,
    conversation_id: UUID,
    count: int = 1,
) -> list[Flag]:
    """Persist ``count`` flags for the conversation via the Postgres repo."""
    repo = PostgresFlagRepository(session)
    flags = [_make_flag(conversation_id, type_=FlagType.goal_fit)] * count
    return await repo.replace_all(conversation_id, flags)


# ---------------------------------------------------------------------------
# GET /conversations/{id}/flags
# ---------------------------------------------------------------------------


class TestGetFlags:
    async def test_get_flags_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id)
        response = await api_client.get(f"/conversations/{conv_id_str}/flags")
        assert response.status_code == 200

    async def test_get_flags_returns_list(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id_str}/flags")).json()
        assert isinstance(data, list)

    async def test_get_flags_returns_seeded_count(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id, count=2)
        data = (await api_client.get(f"/conversations/{conv_id_str}/flags")).json()
        assert len(data) == 2

    async def test_get_flags_empty_when_none_seeded(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        response = await api_client.get(f"/conversations/{conv_id_str}/flags")
        assert response.status_code == 200
        assert response.json() == []

    async def test_get_flags_returns_flag_type(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id_str}/flags")).json()
        assert data[0]["type"] == FlagType.goal_fit.value

    async def test_get_flags_returns_verdict(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id_str}/flags")).json()
        assert data[0]["verdict"] == FlagVerdict.on_target.value

    async def test_get_flags_returns_dismissed_false_by_default(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        await _seed_flags(db_session, conv_id)
        data = (await api_client.get(f"/conversations/{conv_id_str}/flags")).json()
        assert data[0]["dismissed"] is False


# ---------------------------------------------------------------------------
# PATCH /flags/{flag_id}
# ---------------------------------------------------------------------------


class TestPatchFlag:
    async def test_patch_dismissed_returns_200(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        response = await api_client.patch(f"/flags/{flag_id}", json={"dismissed": True})
        assert response.status_code == 200

    async def test_patch_dismissed_reflected_in_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        data = (
            await api_client.patch(f"/flags/{flag_id}", json={"dismissed": True})
        ).json()
        assert data["dismissed"] is True

    async def test_patch_dismissed_reflected_on_subsequent_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        await api_client.patch(f"/flags/{flag_id}", json={"dismissed": True})
        get_data = (
            await api_client.get(f"/conversations/{conv_id_str}/flags")
        ).json()
        matching = [f for f in get_data if f["id"] == flag_id]
        assert len(matching) == 1
        assert matching[0]["dismissed"] is True

    async def test_patch_user_note_persisted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        await api_client.patch(
            f"/flags/{flag_id}", json={"user_note": "I have relevant experience"}
        )
        get_data = (
            await api_client.get(f"/conversations/{conv_id_str}/flags")
        ).json()
        matching = [f for f in get_data if f["id"] == flag_id]
        assert matching[0]["user_note"] == "I have relevant experience"

    async def test_patch_user_note_in_response(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        data = (
            await api_client.patch(
                f"/flags/{flag_id}", json={"user_note": "Handled"}
            )
        ).json()
        assert data["user_note"] == "Handled"

    async def test_patch_preserves_unmodified_fields(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        flags = await _seed_flags(db_session, UUID(conv_id_str))
        flag_id = str(flags[0].id)
        await api_client.patch(f"/flags/{flag_id}", json={"dismissed": True})
        data = (
            await api_client.get(f"/conversations/{conv_id_str}/flags")
        ).json()
        matching = [f for f in data if f["id"] == flag_id]
        # target should still be the original value.
        assert matching[0]["target"] == "Senior Python Developer"

    async def test_patch_unknown_flag_id_returns_404(
        self, api_client: AsyncClient
    ) -> None:
        response = await api_client.patch(
            f"/flags/{uuid4()}", json={"dismissed": True}
        )
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Postgres repository — replace_all round-trip
# ---------------------------------------------------------------------------


class TestPostgresFlagRepository:
    async def test_replace_all_returns_persisted_flags(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        flags = [_make_flag(conv_id)]
        result = await repo.replace_all(conv_id, flags)
        assert len(result) == 1

    async def test_replace_all_assigns_ids(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        result = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        assert all(f.id is not None for f in result)

    async def test_replace_all_assigns_created_at(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        result = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        assert all(f.created_at is not None for f in result)

    async def test_replace_all_second_call_replaces_first(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)

        flag1 = _make_flag(conv_id, type_=FlagType.goal_fit)
        await repo.replace_all(conv_id, [flag1])

        flag2 = _make_flag(conv_id, type_=FlagType.low_confidence)
        await repo.replace_all(conv_id, [flag2])

        stored = await repo.list_by_conversation(conv_id)
        assert len(stored) == 1
        assert stored[0].type == FlagType.low_confidence

    async def test_replace_all_with_empty_list_deletes_all(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        await repo.replace_all(conv_id, [_make_flag(conv_id)])
        await repo.replace_all(conv_id, [])
        stored = await repo.list_by_conversation(conv_id)
        assert stored == []

    async def test_list_by_conversation_returns_empty_when_none(
        self, db_session: AsyncSession
    ) -> None:
        repo = PostgresFlagRepository(db_session)
        result = await repo.list_by_conversation(uuid4())
        assert result == []

    async def test_get_returns_none_when_missing(
        self, db_session: AsyncSession
    ) -> None:
        repo = PostgresFlagRepository(db_session)
        result = await repo.get(uuid4())
        assert result is None

    async def test_get_returns_flag_after_replace_all(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        persisted = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        flag_id = persisted[0].id
        result = await repo.get(flag_id)  # type: ignore[arg-type]
        assert result is not None
        assert result.id == flag_id

    async def test_update_persists_dismissed(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        [flag] = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        from dataclasses import replace as dc_replace

        updated_flag = dc_replace(flag, dismissed=True)
        result = await repo.update(updated_flag)
        assert result.dismissed is True

    async def test_update_persists_user_note(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        [flag] = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        from dataclasses import replace as dc_replace

        updated_flag = dc_replace(flag, user_note="context added")
        result = await repo.update(updated_flag)
        assert result.user_note == "context added"

    async def test_update_reflected_by_get(
        self, db_session: AsyncSession
    ) -> None:
        conv_id_str = await _seed_conversation(db_session)
        conv_id = UUID(conv_id_str)
        repo = PostgresFlagRepository(db_session)
        [flag] = await repo.replace_all(conv_id, [_make_flag(conv_id)])
        from dataclasses import replace as dc_replace

        updated_flag = dc_replace(flag, dismissed=True, user_note="done")
        await repo.update(updated_flag)
        stored = await repo.get(flag.id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.dismissed is True
        assert stored.user_note == "done"
