"""AddNote use case (FR-09).

Persists a free-tagged user note on a conversation and records a ``note_added`` value
event (FR-13). The blank-body guard runs **before** any write, so a whitespace-only note
is rejected with :class:`ValidationError` and persists nothing. On success the note is
saved and one ``note_added`` ``action_event`` row is emitted best-effort via
``record_action_safely`` (a recorder failure never fails the action — FR-13 / ADR-016).
``occurred_at`` is the action moment (a note has no source date).

Depends only on the ``NoteRepository`` port (and the optional recorder), so it is
unit-tested against the in-memory fake.
"""

from datetime import UTC, datetime
from uuid import UUID

from features.tracking.application.ports.outbound import NoteRepository
from features.tracking.domain.models import Note
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType
from shared.errors import ValidationError


class AddNote:
    """Persist a free-tagged note on a conversation and record the value event (FR-09)."""

    def __init__(
        self,
        notes: NoteRepository,
        *,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._notes = notes
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        conversation_id: UUID,
        body: str,
        tags: list[str] | None = None,
    ) -> Note:
        # Reject a blank/whitespace-only note BEFORE any write so nothing is persisted.
        if not body.strip():
            raise ValidationError("Note body must not be blank")

        note = await self._notes.add(
            Note(
                conversation_id=conversation_id,
                body=body,
                tags=list(tags) if tags is not None else [],
            )
        )
        # A saved note is a ``note_added`` value event (FR-13). The moment is the event
        # date (no source date for a note). Best-effort: a recorder failure must not fail
        # the add (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.note_added,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )
        return note
