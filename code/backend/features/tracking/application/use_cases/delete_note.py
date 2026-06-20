"""DeleteNote use case (FR-09).

Deletes a single conversation note by id. Raises :class:`NotFoundError` when the
repository reports nothing was removed (an unknown id), which the HTTP layer maps to a
404. Depends only on the ``NoteRepository`` port — unit-tested against the in-memory fake.
"""

from uuid import UUID

from features.tracking.application.ports.outbound import NoteRepository
from shared.errors import NotFoundError


class DeleteNote:
    """Delete a conversation note by id (404 when it does not exist)."""

    def __init__(self, notes: NoteRepository) -> None:
        self._notes = notes

    async def execute(self, note_id: UUID) -> None:
        removed = await self._notes.delete(note_id)
        if not removed:
            raise NotFoundError(f"Note {note_id} does not exist")
