"""Unit tests for the ListConversations use case (FR-12).

The use-case is a thin application-layer delegator: it forwards the
:class:`ConversationFilters` it receives to the ``ConversationQuery`` port and
returns the :class:`PagedConversations` the port produces — no extra logic. These
tests pin exactly that contract against an in-memory fake query, so the use-case
stays free of any SQLAlchemy / FastAPI dependency (ADR-003 hexagonal boundary).

Covered:
- ``execute`` returns the port's ``PagedConversations`` unchanged.
- The ``ConversationFilters`` argument is passed through verbatim (no mutation).
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.tracking.application.ports.outbound import ConversationQuery
from features.tracking.application.use_cases.list_conversations import (
    ListConversations,
)
from features.tracking.domain.models import (
    ConversationFilters,
    ConversationListItem,
    PagedConversations,
)
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
)

pytestmark = pytest.mark.asyncio

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


class FakeConversationQuery:
    """In-memory ``ConversationQuery``. Records the filters it was called with and
    returns a fixed :class:`PagedConversations` so the delegation is observable."""

    def __init__(self, result: PagedConversations) -> None:
        self._result = result
        self.received: ConversationFilters | None = None

    async def list_conversations(
        self, filters: ConversationFilters
    ) -> PagedConversations:
        self.received = filters
        return self._result


def _make_item(**overrides: object) -> ConversationListItem:
    defaults: dict[str, object] = dict(
        id=uuid4(),
        hiring_company="Globex Corp",
        role_title="Staff Engineer",
        channel=Channel.email,
        direction=Direction.inbound,
        status=ConversationStatus.open,
        stage=ConversationStage.new,
        needs_response=True,
        updated_at=_NOW,
    )
    defaults.update(overrides)
    return ConversationListItem(**defaults)  # type: ignore[arg-type]


class TestListConversationsDelegation:
    async def test_returns_paged_conversations_from_query(self) -> None:
        expected = PagedConversations(
            items=[_make_item()], total=1, page=1, page_size=20
        )
        query = FakeConversationQuery(expected)
        uc = ListConversations(query=query)

        result = await uc.execute(ConversationFilters())

        assert result is expected

    async def test_passes_filters_through_unchanged(self) -> None:
        query = FakeConversationQuery(
            PagedConversations(items=[], total=0, page=2, page_size=5)
        )
        uc = ListConversations(query=query)
        filters = ConversationFilters(
            stage=ConversationStage.new,
            company="globex",
            channel=Channel.email,
            status=ConversationStatus.open,
            needs_response=True,
            direction=Direction.inbound,
            page=2,
            page_size=5,
        )

        await uc.execute(filters)

        assert query.received == filters

    async def test_query_satisfies_protocol(self) -> None:
        query = FakeConversationQuery(
            PagedConversations(items=[], total=0, page=1, page_size=20)
        )
        assert isinstance(query, ConversationQuery)

    async def test_empty_result_passthrough(self) -> None:
        expected = PagedConversations(items=[], total=0, page=1, page_size=20)
        uc = ListConversations(query=FakeConversationQuery(expected))

        result = await uc.execute(ConversationFilters())

        assert result.items == []
        assert result.total == 0
