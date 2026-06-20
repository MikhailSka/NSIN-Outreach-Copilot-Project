"""Postgres adapter for the action-event recorder port (FR-13 / ADR-016).

The sole SQLAlchemy-aware layer for the analytics WRITE seam: ``record`` inserts one
``action_event`` row. ``flush`` (not ``commit``) leaves the transaction with the
caller, so the event commits in the SAME transaction as the action that produced it —
either both land or neither does (no orphaned/missing analytics rows). ``created_at`` is
DB-stamped (server default), so only ``occurred_at`` (the event date) is supplied here.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.enums import ActionEventType
from shared.db.models.action_event import ActionEvent as ActionEventRow


class PostgresActionEventRecorder:
    """Implements ``shared.analytics.recorder.ActionEventRecorder`` over Postgres."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        action_type: ActionEventType,
        occurred_at: datetime,
        conversation_id: UUID | None = None,
    ) -> None:
        self._session.add(
            ActionEventRow(
                action_type=action_type,
                occurred_at=occurred_at,
                conversation_id=conversation_id,
            )
        )
        # flush (not commit): the row joins the caller's transaction so the event and
        # the action it measures commit together (ADR-016 — no half-counted action).
        await self._session.flush()
