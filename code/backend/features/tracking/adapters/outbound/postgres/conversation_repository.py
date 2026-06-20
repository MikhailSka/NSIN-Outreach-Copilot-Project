"""Postgres adapter for :class:`ConversationRepository` (ADR-003).

Maps the ``Conversation`` ORM row ↔ the ``Conversation`` domain dataclass and is
the sole SQLAlchemy-aware layer for conversations. On insert, fields left ``None``
in the domain object (``direction``/``status``/``stage``/``needs_response``) fall
through to the schema's server defaults; ``refresh`` reads them back so the caller
sees the seeded values. ``flush`` (not ``commit``) keeps the transaction with the
caller (and the test rollback fixture).
"""

from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import Conversation as ConversationDomain
from shared.db.enums import ConversationStatus
from shared.db.models.pipeline import Conversation as ConversationRow


class PostgresConversationRepository:
    """Implements ``...ports.outbound.ConversationRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ConversationRow) -> ConversationDomain:
        return ConversationDomain(
            id=row.id,
            contact_id=row.contact_id,
            hiring_company=row.hiring_company,
            role_title=row.role_title,
            channel=row.channel,
            direction=row.direction,
            status=row.status,
            stage=row.stage,
            outcome=row.outcome,
            needs_response=row.needs_response,
            analysis_status=row.analysis_status,
            next_action=row.next_action,
            notes=row.notes,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _apply(self, row: ConversationRow, conversation: ConversationDomain) -> None:
        """Copy domain fields onto an ORM row, skipping server-defaulted fields
        that the caller left unset (so the DB default applies on insert)."""
        row.contact_id = conversation.contact_id
        row.hiring_company = conversation.hiring_company
        row.role_title = conversation.role_title
        row.channel = conversation.channel
        row.outcome = conversation.outcome
        # analysis_status (ADR-006) is non-optional and defaults to "ready" — which
        # equals the DB server_default — so writing it on insert is a no-op change for
        # the normal capture path, while the re-analyze / background paths set it
        # explicitly through ``update`` / ``set_analysis_status``.
        row.analysis_status = conversation.analysis_status
        row.next_action = conversation.next_action
        row.notes = conversation.notes
        if conversation.direction is not None:
            row.direction = conversation.direction
        if conversation.status is not None:
            row.status = conversation.status
        if conversation.stage is not None:
            row.stage = conversation.stage
        if conversation.needs_response is not None:
            row.needs_response = conversation.needs_response

    async def add(self, conversation: ConversationDomain) -> ConversationDomain:
        row = ConversationRow(contact_id=conversation.contact_id)
        self._apply(row, conversation)
        self._session.add(row)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def get(self, conversation_id: UUID) -> ConversationDomain | None:
        row = await self._session.get(ConversationRow, conversation_id)
        return self._to_domain(row) if row is not None else None

    async def update(self, conversation: ConversationDomain) -> ConversationDomain:
        if conversation.id is None:
            raise ValueError("Cannot update a Conversation without an id.")
        row = await self._session.get(ConversationRow, conversation.id)
        if row is None:
            raise ValueError(f"Conversation {conversation.id} does not exist.")
        self._apply(row, conversation)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)

    async def set_analysis_status(
        self, conversation_id: UUID, status: str
    ) -> bool:
        """Set just the ADR-006 async-pipeline status, leaving every other field.

        A focused single-column write (no read-modify-write of the whole aggregate)
        so the ``POST /messages`` request, the re-analyze endpoint, and the background
        task can flip ``"ready"`` / ``"analyzing"`` / ``"failed"`` cheaply. ``flush``
        (not ``commit``) keeps the write in the caller's transaction. Returns ``False``
        (no-op) when the conversation does not exist — the background failure path is
        best-effort and must not raise on a since-deleted conversation."""
        result = await self._session.execute(
            update(ConversationRow)
            .where(ConversationRow.id == conversation_id)
            .values(analysis_status=status)
        )
        await self._session.flush()
        return (result.rowcount or 0) > 0

    async def delete(self, conversation_id: UUID) -> bool:
        """Delete a conversation; the DB ``ON DELETE CASCADE`` (migration 0009) removes
        its messages/extraction/brief/drafts/flags/stage-events, and SET NULL unlinks
        its import-staging row. The contact is kept. Returns ``False`` (no-op) when the
        conversation does not exist (FR-18 idempotency)."""
        row = await self._session.get(ConversationRow, conversation_id)
        if row is None:
            return False
        await self._session.delete(row)
        await self._session.flush()
        return True

    async def delete_all(self) -> int:
        """Delete every conversation (FR-18 reset-history). The DB ``ON DELETE
        CASCADE`` (migration 0009) removes each one's messages/extraction/brief/
        drafts/flags/stage-events, and SET NULL unlinks its import-staging row.
        Issued as a single bulk DELETE — the cascade is DB-enforced, so it fires
        without loading rows into the session. Returns the number removed."""
        result = await self._session.execute(delete(ConversationRow))
        await self._session.flush()
        return result.rowcount or 0

    async def list_by_contact(self, contact_id: UUID) -> list[ConversationDomain]:
        result = await self._session.execute(
            select(ConversationRow).where(ConversationRow.contact_id == contact_id)
        )
        return [self._to_domain(row) for row in result.scalars().all()]

    async def find_open_by_contact(
        self, contact_id: UUID
    ) -> ConversationDomain | None:
        """The contact's open conversation, most-recently-updated first (FR-11)."""
        result = await self._session.execute(
            select(ConversationRow)
            .where(
                ConversationRow.contact_id == contact_id,
                ConversationRow.status == ConversationStatus.open,
            )
            .order_by(ConversationRow.updated_at.desc())
            .limit(1)
        )
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def list_open(self) -> list[ConversationDomain]:
        """Every open conversation — the FR-11 identity-merge dedupe candidate set."""
        result = await self._session.execute(
            select(ConversationRow).where(
                ConversationRow.status == ConversationStatus.open
            )
        )
        return [self._to_domain(row) for row in result.scalars().all()]
