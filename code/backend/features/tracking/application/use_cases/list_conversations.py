"""ListConversations use case (FR-12).

Serves the pipeline dashboard list. The use-case itself is intentionally thin: it
holds no query logic — the AND-combined filtering, the ``needs_response``-then-
``updated_at`` sort, the joins for ``summary`` / ``goal_fit``, and the pagination
all live behind the :class:`ConversationQuery` port (a Postgres adapter in
production). Keeping that boundary means the use-case depends only on the port and
the domain value objects, so it is unit-tested against an in-memory fake.
"""

from features.tracking.application.ports.outbound import ConversationQuery
from features.tracking.domain.models import ConversationFilters, PagedConversations


class ListConversations:
    """Return a filtered, sorted, paginated page of pipeline rows (FR-12)."""

    def __init__(self, query: ConversationQuery) -> None:
        self._query = query

    async def execute(self, filters: ConversationFilters) -> PagedConversations:
        return await self._query.list_conversations(filters)
