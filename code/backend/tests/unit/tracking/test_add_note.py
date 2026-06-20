"""Unit tests for the AddNote use-case (FR-09).

``AddNote`` powers the "add a note" affordance: it builds a domain :class:`Note` from
the user's input and persists it via ``NoteRepository.add`` (a single insert), then
records one ``note_added`` value event best-effort (FR-13 / ADR-016).

Scenarios:
- A blank / whitespace-only body raises ``ValidationError`` and persists NOTHING.
- A valid note is built + persisted with the supplied fields, server id/created_at set.
- ``tags`` default to an empty list when omitted.
- On success exactly one ``note_added`` event is recorded for the conversation.
- A recorder failure is swallowed (the note is still saved and returned).
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.tracking.application.use_cases.add_note import AddNote
from features.tracking.domain.models import Note
from shared.db.enums import ActionEventType
from shared.errors import ValidationError
from tests.fakes.analytics_fakes import (
    FakeActionEventRecorder,
    RaisingActionEventRecorder,
)
from tests.fakes.tracking_fakes import InMemoryNoteRepository

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()


class TestAddNoteBlankBody:
    async def test_blank_body_raises_validation_error(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        with pytest.raises(ValidationError):
            await uc.execute(conversation_id=CONV_ID, body="   ")

    async def test_empty_body_raises_validation_error(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        with pytest.raises(ValidationError):
            await uc.execute(conversation_id=CONV_ID, body="")

    async def test_blank_body_persists_nothing(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        with pytest.raises(ValidationError):
            await uc.execute(conversation_id=CONV_ID, body="\t\n ")
        assert repo.count() == 0

    async def test_blank_body_records_no_event(self) -> None:
        repo = InMemoryNoteRepository()
        recorder = FakeActionEventRecorder()
        uc = AddNote(notes=repo, recorder=recorder)
        with pytest.raises(ValidationError):
            await uc.execute(conversation_id=CONV_ID, body="  ")
        assert recorder.events == []


class TestAddNoteBuildsAndPersists:
    async def test_returns_a_note(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        result = await uc.execute(
            conversation_id=CONV_ID, body="Follow up next week", tags=["follow-up"]
        )
        assert isinstance(result, Note)

    async def test_carries_supplied_fields(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            body="Strong fit, salary unclear",
            tags=["fit", "salary"],
        )
        assert result.conversation_id == CONV_ID
        assert result.body == "Strong fit, salary unclear"
        assert result.tags == ["fit", "salary"]

    async def test_persists_in_repository(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        await uc.execute(conversation_id=CONV_ID, body="Note one", tags=[])
        stored = await repo.list_by_conversation(CONV_ID)
        assert len(stored) == 1
        assert stored[0].body == "Note one"

    async def test_assigns_server_fields(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        result = await uc.execute(conversation_id=CONV_ID, body="Note")
        # The fake mirrors the Postgres adapter: id + created_at assigned on persist.
        assert result.id is not None
        assert result.created_at is not None

    async def test_tags_default_to_empty_list(self) -> None:
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        result = await uc.execute(conversation_id=CONV_ID, body="No tags here")
        assert result.tags == []


class TestAddNoteRecordsEvent:
    async def test_records_one_note_added_event(self) -> None:
        repo = InMemoryNoteRepository()
        recorder = FakeActionEventRecorder()
        uc = AddNote(notes=repo, recorder=recorder)
        await uc.execute(conversation_id=CONV_ID, body="Recorded note")
        assert len(recorder.events) == 1
        event = recorder.events[0]
        assert event.action_type is ActionEventType.note_added
        assert event.conversation_id == CONV_ID

    async def test_no_recorder_still_persists(self) -> None:
        # recorder=None must be a no-op (note still saved) — the unit-test default path.
        repo = InMemoryNoteRepository()
        uc = AddNote(notes=repo)
        result = await uc.execute(conversation_id=CONV_ID, body="Note")
        assert result.id is not None
        assert repo.count() == 1

    async def test_recorder_failure_is_swallowed(self) -> None:
        # A recorder error must NOT fail the add (best-effort, ADR-016).
        repo = InMemoryNoteRepository()
        recorder = RaisingActionEventRecorder()
        uc = AddNote(notes=repo, recorder=recorder)
        result = await uc.execute(conversation_id=CONV_ID, body="Note")
        assert result.id is not None
        assert repo.count() == 1
        assert recorder.calls == 1  # recording was attempted
