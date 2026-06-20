"""Unit tests for the DeleteNote use-case (FR-09).

``DeleteNote`` removes a single conversation note by id and raises
:class:`NotFoundError` when the repository reports nothing was removed (an unknown id).

Scenarios:
- Deleting an existing note removes it (repository no longer lists it).
- Deleting an absent id raises ``NotFoundError``.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.tracking.application.use_cases.add_note import AddNote
from features.tracking.application.use_cases.delete_note import DeleteNote
from shared.errors import NotFoundError
from tests.fakes.tracking_fakes import InMemoryNoteRepository

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()


class TestDeleteNote:
    async def test_deletes_existing_note(self) -> None:
        repo = InMemoryNoteRepository()
        note = await AddNote(notes=repo).execute(conversation_id=CONV_ID, body="Note")
        assert note.id is not None

        await DeleteNote(notes=repo).execute(note.id)

        remaining = await repo.list_by_conversation(CONV_ID)
        assert remaining == []

    async def test_deletes_only_the_target_note(self) -> None:
        repo = InMemoryNoteRepository()
        add = AddNote(notes=repo)
        first = await add.execute(conversation_id=CONV_ID, body="First")
        second = await add.execute(conversation_id=CONV_ID, body="Second")
        assert first.id is not None and second.id is not None

        await DeleteNote(notes=repo).execute(first.id)

        remaining = await repo.list_by_conversation(CONV_ID)
        assert [n.id for n in remaining] == [second.id]

    async def test_unknown_id_raises_not_found(self) -> None:
        repo = InMemoryNoteRepository()
        with pytest.raises(NotFoundError):
            await DeleteNote(notes=repo).execute(uuid4())
