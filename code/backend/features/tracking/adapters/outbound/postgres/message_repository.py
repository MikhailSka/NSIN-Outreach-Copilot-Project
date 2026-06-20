"""Postgres adapter for :class:`MessageRepository` (ADR-003).

Maps the ``Message`` ORM row ↔ the ``Message`` domain dataclass. ``body`` is
persisted verbatim (TEXT, no normalization). Reads that order a thread use
``sent_at`` (FR-09). ``flush`` (not ``commit``) leaves the transaction to the
caller and surfaces the unique-``external_id`` violation at the call site.
"""

from uuid import UUID

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import Message as MessageDomain
from shared.db.models.pipeline import Message as MessageRow


class PostgresMessageRepository:
    """Implements ``...ports.outbound.MessageRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: MessageRow) -> MessageDomain:
        return MessageDomain(
            id=row.id,
            conversation_id=row.conversation_id,
            direction=row.direction,
            channel=row.channel,
            body=row.body,
            source=row.source,
            external_id=row.external_id,
            sent_at=row.sent_at,
            ingested_at=row.ingested_at,
            is_recruitment=row.is_recruitment,
            category=row.category,
            classification_confidence=row.classification_confidence,
            classified_by=row.classified_by,
            processed=row.processed,
        )

    async def add(self, message: MessageDomain) -> MessageDomain:
        row = MessageRow(
            conversation_id=message.conversation_id,
            direction=message.direction,
            channel=message.channel,
            body=message.body,
            source=message.source,
            external_id=message.external_id,
            sent_at=message.sent_at,
            is_recruitment=message.is_recruitment,
            category=message.category,
            classification_confidence=message.classification_confidence,
            classified_by=message.classified_by,
        )
        # 'processed' has a server default (false); only set it when explicitly given.
        if message.processed is not None:
            row.processed = message.processed
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def get_by_external_id(self, external_id: str) -> MessageDomain | None:
        result = await self._session.execute(
            select(MessageRow).where(MessageRow.external_id == external_id)
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row is not None else None

    async def list_by_conversation(self, conversation_id: UUID) -> list[MessageDomain]:
        result = await self._session.execute(
            select(MessageRow)
            .where(MessageRow.conversation_id == conversation_id)
            .order_by(MessageRow.sent_at)
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def latest_for_conversation(
        self, conversation_id: UUID
    ) -> MessageDomain | None:
        result = await self._session.execute(
            select(MessageRow)
            .where(MessageRow.conversation_id == conversation_id)
            .order_by(desc(MessageRow.sent_at))
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return self._to_domain(row) if row is not None else None

    async def reassign_conversation(
        self, from_conversation_id: UUID, to_conversation_id: UUID
    ) -> int:
        """Move every message from one conversation to another (FR-11 merge).

        A single bulk UPDATE — used by the dedupe merge to graft a duplicate's thread
        onto the survivor before the duplicate is deleted. ``external_id`` stays unique
        (each message belongs to one conversation), so no conflict arises. ``flush``
        (not ``commit``) keeps the write in the caller's transaction. Returns the count
        moved."""
        result = await self._session.execute(
            update(MessageRow)
            .where(MessageRow.conversation_id == from_conversation_id)
            .values(conversation_id=to_conversation_id)
        )
        await self._session.flush()
        return result.rowcount or 0
