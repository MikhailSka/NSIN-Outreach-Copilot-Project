"""Postgres adapter for :class:`ConversationQuery` — the FR-12 list read-model.

The sole SQLAlchemy-aware layer for the dashboard list query (ADR-003). It answers
``ConversationQuery.list_conversations`` with ONE select that:

* LEFT JOINs ``extractions`` (1:1 per conversation) for ``summary`` and to **fall
  back** the conversation's ``hiring_company`` / ``role_title`` to the extraction's
  values when the curated record's are null;
* LEFT JOINs the conversation's ``goal_fit`` flag (FR-08) for its ``verdict`` — via
  a correlated scalar subquery so a conversation with several flags never multiplies
  list rows;
* applies the :class:`ConversationFilters` with AND (``company`` = case-insensitive
  substring on the *effective* hiring company; the rest exact);
* sorts ``needs_response`` DESC then by the **latest message's ``sent_at``** DESC — the
  conversation's real event date (FR-09), falling back to ``created_at`` for a
  conversation with no messages — so a thread whose newest message is older sorts below
  one with a newer newest-message, regardless of insertion/``updated_at`` order;
* paginates with LIMIT/OFFSET and runs a second COUNT over the same filters for the
  total.

Mirrors the other tracking adapters: ``flush``-free reads, plain scalars/enums out,
domain dataclasses in the return — no ORM rows leak past this layer.
"""

from sqlalchemy import ColumnElement, RowMapping, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from features.tracking.domain.models import (
    ConversationFilters,
    ConversationListItem,
    PagedConversations,
)
from shared.db.enums import FlagType
from shared.db.models.ai_artifacts import Extraction as ExtractionRow
from shared.db.models.ai_artifacts import Flag as FlagRow
from shared.db.models.pipeline import Conversation as ConversationRow
from shared.db.models.pipeline import Message as MessageRow


class PostgresConversationQuery:
    """Implements ``...ports.outbound.ConversationQuery`` for the FR-12 list."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _effective_company() -> ColumnElement[str | None]:
        """Conversation's hiring_company, falling back to the extraction's hiring then
        recruiter company — so an agency lead whose client is unnamed (only the sender's
        org, e.g. "Exadel") still shows a company instead of "Unknown company"."""
        return func.coalesce(
            ConversationRow.hiring_company,
            ExtractionRow.hiring_company,
            ExtractionRow.recruiter_company,
        )

    @staticmethod
    def _effective_role() -> ColumnElement[str | None]:
        """Conversation's role_title, falling back to the extraction's."""
        return func.coalesce(ConversationRow.role_title, ExtractionRow.role_title)

    @staticmethod
    def _goal_fit_verdict() -> ColumnElement[object]:
        """Correlated scalar: the verdict of this conversation's goal_fit flag.

        A subquery (not a join) so a conversation with multiple flags does not
        multiply list rows. ``limit(1)`` guards against more than one goal_fit row.
        """
        return (
            select(FlagRow.verdict)
            .where(
                FlagRow.conversation_id == ConversationRow.id,
                FlagRow.type == FlagType.goal_fit,
            )
            .order_by(FlagRow.created_at.desc())
            .limit(1)
            .correlate(ConversationRow)
            .scalar_subquery()
        )

    @staticmethod
    def _latest_event_at() -> ColumnElement[object]:
        """Correlated scalar: this conversation's **event date** for list ordering.

        The latest message's ``sent_at`` (the real source/event date, FR-09), falling
        back to the conversation's ``created_at`` when it has no messages yet — so a
        conversation always has a sortable event date. A correlated subquery (not a
        join) keeps the list one row per conversation. The ``(conversation_id,
        sent_at)`` index (``idx_msg_thread_order``) serves the inner MAX efficiently.
        """
        max_sent_at = (
            select(func.max(MessageRow.sent_at))
            .where(MessageRow.conversation_id == ConversationRow.id)
            .correlate(ConversationRow)
            .scalar_subquery()
        )
        return func.coalesce(max_sent_at, ConversationRow.created_at)

    def _apply_filters(
        self, stmt: Select, filters: ConversationFilters
    ) -> Select:
        """AND every supplied filter onto ``stmt`` (unset filters are skipped)."""
        if filters.stage is not None:
            stmt = stmt.where(ConversationRow.stage == filters.stage)
        if filters.channel is not None:
            stmt = stmt.where(ConversationRow.channel == filters.channel)
        if filters.status is not None:
            stmt = stmt.where(ConversationRow.status == filters.status)
        if filters.needs_response is not None:
            stmt = stmt.where(ConversationRow.needs_response == filters.needs_response)
        if filters.direction is not None:
            stmt = stmt.where(ConversationRow.direction == filters.direction)
        if filters.company is not None:
            # Case-insensitive substring on the *effective* hiring company.
            stmt = stmt.where(self._effective_company().ilike(f"%{filters.company}%"))
        if filters.goal_fit is not None:
            stmt = stmt.where(self._goal_fit_verdict() == filters.goal_fit)
        return stmt

    async def list_conversations(
        self, filters: ConversationFilters
    ) -> PagedConversations:
        verdict = self._goal_fit_verdict()

        rows_stmt = (
            select(
                ConversationRow.id,
                self._effective_company().label("hiring_company"),
                self._effective_role().label("role_title"),
                ConversationRow.channel,
                ConversationRow.direction,
                ConversationRow.status,
                ConversationRow.stage,
                ConversationRow.needs_response,
                ConversationRow.updated_at,
                ConversationRow.analysis_status,
                self._latest_event_at().label("last_message_at"),
                ExtractionRow.summary.label("summary"),
                verdict.label("goal_fit"),
            )
            .select_from(ConversationRow)
            .join(
                ExtractionRow,
                ExtractionRow.conversation_id == ConversationRow.id,
                isouter=True,
            )
        )
        rows_stmt = self._apply_filters(rows_stmt, filters)

        # Default sort: needs-response first, then by the latest message's real event
        # date DESC (FR-09) — NOT updated_at/insertion order — so a back-imported or
        # back-dated thread sorts into its true position. ``updated_at`` is a final
        # tiebreaker for conversations whose event dates are equal (or both message-less
        # with the same created_at).
        rows_stmt = rows_stmt.order_by(
            ConversationRow.needs_response.desc(),
            self._latest_event_at().desc(),
            ConversationRow.updated_at.desc(),
        )

        page = max(filters.page, 1)
        page_size = max(filters.page_size, 1)
        rows_stmt = rows_stmt.limit(page_size).offset((page - 1) * page_size)

        result = await self._session.execute(rows_stmt)
        items = [self._to_item(row) for row in result.mappings().all()]

        # Total over the SAME filters (before pagination), for the page controls.
        count_stmt = (
            select(func.count())
            .select_from(ConversationRow)
            .join(
                ExtractionRow,
                ExtractionRow.conversation_id == ConversationRow.id,
                isouter=True,
            )
        )
        count_stmt = self._apply_filters(count_stmt, filters)
        total = await self._session.scalar(count_stmt) or 0

        return PagedConversations(
            items=items, total=total, page=page, page_size=page_size
        )

    @staticmethod
    def _to_item(row: RowMapping) -> ConversationListItem:
        return ConversationListItem(
            id=row["id"],
            hiring_company=row["hiring_company"],
            role_title=row["role_title"],
            channel=row["channel"],
            direction=row["direction"],
            status=row["status"],
            stage=row["stage"],
            needs_response=row["needs_response"],
            updated_at=row["updated_at"],
            analysis_status=row["analysis_status"],
            last_message_at=row["last_message_at"],
            summary=row["summary"],
            goal_fit=row["goal_fit"],
        )
