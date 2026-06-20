"""ListNotes use case (FR-09).

Returns a conversation's notes newest-first (the repository owns the ordering). A thin
read-side wrapper over the ``NoteRepository`` port — mirrors how the other tracking reads
are exposed and keeps the HTTP layer free of repository details. Notes are advisory, so
an empty conversation yields ``[]`` (never a 404). Unit-tested against the in-memory fake.
"""

from uuid import UUID

from features.tracking.application.ports.outbound import NoteRepository
from features.tracking.domain.models import Note


class ListNotes:
    """List a conversation's notes, newest first (an empty list when none)."""

    def __init__(self, notes: NoteRepository) -> None:
        self._notes = notes

    async def execute(self, conversation_id: UUID) -> list[Note]:
        return await self._notes.list_by_conversation(conversation_id)
