"""Unit tests for the ListNotes use case (FR-09).

A thin read-side wrapper over the ``NoteRepository`` port: it returns a conversation's
notes (newest-first, ordering owned by the repo) and an empty list — never a 404 — for a
conversation with none. Driven against the in-memory fake.
"""

from uuid import uuid4

import pytest

from features.tracking.application.use_cases.list_notes import ListNotes
from features.tracking.domain.models import Note
from tests.fakes.tracking_fakes import InMemoryNoteRepository

pytestmark = pytest.mark.asyncio


class TestListNotes:
    async def test_empty_list_for_unknown_conversation(self) -> None:
        result = await ListNotes(InMemoryNoteRepository()).execute(uuid4())
        assert result == []

    async def test_returns_only_the_conversations_notes(self) -> None:
        repo = InMemoryNoteRepository()
        conv = uuid4()
        await repo.add(Note(conversation_id=conv, body="first", tags=["Question"]))
        await repo.add(Note(conversation_id=conv, body="second"))
        await repo.add(Note(conversation_id=uuid4(), body="other-conv"))  # must not leak in

        result = await ListNotes(repo).execute(conv)
        assert {n.body for n in result} == {"first", "second"}
        assert all(n.conversation_id == conv for n in result)

    async def test_delegates_to_the_repository_newest_first(self) -> None:
        # The use-case is a pass-through: its result IS the repo's newest-first list.
        repo = InMemoryNoteRepository()
        conv = uuid4()
        await repo.add(Note(conversation_id=conv, body="a"))
        await repo.add(Note(conversation_id=conv, body="b"))

        result = await ListNotes(repo).execute(conv)
        assert result == await repo.list_by_conversation(conv)
        # newest-first invariant: created_at descending.
        times = [n.created_at for n in result]
        assert times == sorted(times, reverse=True)
