"""Postgres adapter for :class:`DraftRepository` (ADR-003).

Maps the ``Draft`` ORM row ↔ the ``Draft`` domain dataclass and is the sole
SQLAlchemy-aware layer for drafts. Unlike the 1:1 extraction / research tables,
``drafts`` is 1:N per conversation with exactly one ``is_current=True`` at a time,
so there is no upsert: ``add`` always inserts, and the regeneration lifecycle is
``demote_current`` (flip the live row to ``False``) then ``add`` (insert the new
live row).

``included_points`` is a JSONB column round-tripping as a plain Python ``list``;
a stored ``NULL`` is normalised back to ``[]`` so the domain default holds.
``flush`` (not ``commit``) keeps the transaction with the caller (and the test
rollback fixture); ``refresh`` reads server-assigned ``id`` / ``generated_at`` back
so the returned domain object is fully populated.
"""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from features.drafting.domain.models import Draft
from shared.db.models.ai_artifacts import Draft as DraftRow
from shared.errors import NotFoundError


class PostgresDraftRepository:
    """Implements ``features.drafting.application.ports.outbound.DraftRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: DraftRow) -> Draft:
        return Draft(
            id=row.id,
            conversation_id=row.conversation_id,
            body=row.body,
            tone=row.tone,
            length_target=row.length_target,
            included_points=list(row.included_points or []),
            edited_body=row.edited_body,
            edited_by_user=row.edited_by_user,
            is_current=row.is_current,
            generated_at=row.generated_at,
        )

    async def get_current(self, conversation_id: UUID) -> Draft | None:
        result = await self._session.execute(
            select(DraftRow).where(
                DraftRow.conversation_id == conversation_id,
                DraftRow.is_current.is_(True),
            )
        )
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def demote_current(self, conversation_id: UUID) -> None:
        # Flip every current draft for this conversation to is_current=False.
        # ``fetch`` keeps the session's identity map consistent so a subsequent
        # get_current in the same transaction sees the change.
        await self._session.execute(
            update(DraftRow)
            .where(
                DraftRow.conversation_id == conversation_id,
                DraftRow.is_current.is_(True),
            )
            .values(is_current=False)
            .execution_options(synchronize_session="fetch")
        )

    async def add(self, draft: Draft) -> Draft:
        row = DraftRow(
            conversation_id=draft.conversation_id,
            body=draft.body,
            tone=draft.tone,
            length_target=draft.length_target,
            included_points=list(draft.included_points),
            edited_body=draft.edited_body,
            edited_by_user=draft.edited_by_user,
            is_current=draft.is_current,
        )
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def update(self, draft: Draft) -> Draft:
        # In-place update of an existing draft (FR-15 edit): the row is loaded by
        # its primary key and its mutable fields are overwritten — unlike ``add``,
        # which always inserts. ``drafts`` has no ``updated_at`` column (only the
        # server-assigned ``generated_at`` from creation), so nothing time-related
        # is touched here. ``flush`` keeps the transaction with the caller.
        if draft.id is None:
            raise NotFoundError("Cannot update a draft without an id")
        row = await self._session.get(DraftRow, draft.id)
        if row is None:
            raise NotFoundError(f"Draft {draft.id} does not exist")
        row.body = draft.body
        row.tone = draft.tone
        row.length_target = draft.length_target
        row.included_points = list(draft.included_points)
        row.edited_body = draft.edited_body
        row.edited_by_user = draft.edited_by_user
        row.is_current = draft.is_current
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
