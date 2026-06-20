"""Postgres adapter for :class:`NoteRepository` (ADR-003).

Maps the ``ConversationNote`` ORM row ↔ the ``Note`` domain dataclass. ``body`` is
persisted verbatim (TEXT) and ``tags`` is a JSONB string array. ``id`` is a UUID and
``created_at`` defaults to ``now()`` server-side, so both are read back after ``flush``
+ ``refresh``. ``list_by_conversation`` orders by ``created_at`` DESC (newest first).
``delete`` issues a single DELETE and reports whether a row was removed (idempotent).
``flush`` (not ``commit``) leaves the transaction to the caller.
"""

from uuid import UUID

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import Note as NoteDomain
from shared.db.models.pipeline import ConversationNote as NoteRow


class PostgresNoteRepository:
    """Implements ``...ports.outbound.NoteRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: NoteRow) -> NoteDomain:
        return NoteDomain(
            id=row.id,
            conversation_id=row.conversation_id,
            body=row.body,
            tags=list(row.tags),
            created_at=row.created_at,
        )

    async def add(self, note: NoteDomain) -> NoteDomain:
        row = NoteRow(
            conversation_id=note.conversation_id,
            body=note.body,
            tags=list(note.tags),
        )
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def list_by_conversation(self, conversation_id: UUID) -> list[NoteDomain]:
        result = await self._session.execute(
            select(NoteRow)
            .where(NoteRow.conversation_id == conversation_id)
            .order_by(desc(NoteRow.created_at))
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def delete(self, note_id: UUID) -> bool:
        result = await self._session.execute(
            delete(NoteRow).where(NoteRow.id == note_id)
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0
