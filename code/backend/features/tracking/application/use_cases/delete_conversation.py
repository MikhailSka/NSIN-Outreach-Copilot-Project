"""DeleteConversation use case (FR-18 — data management & deletion).

Deletes one conversation; its children (messages, extraction, brief, drafts, flags,
stage events) are removed by the DB ``ON DELETE CASCADE`` (migration 0009), and its
import-staging row is **unlinked** (``conversation_id`` → NULL), never deleted, so a
re-sync does not silently re-import a thread the user removed ([[FR-11]]). The
**contact is kept** — it may own other conversations.

Raises :class:`NotFoundError` (→ 404) when the conversation does not exist, so the API
surfaces a clear "not found" rather than silently succeeding. Depends only on the
outbound port, so it is unit-tested against the in-memory fake.
"""

from uuid import UUID

from features.tracking.application.ports.outbound import ConversationRepository
from shared.errors import NotFoundError


class DeleteConversation:
    """Delete a single conversation and (via DB cascade) all of its child records."""

    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    async def execute(self, conversation_id: UUID) -> None:
        deleted = await self._conversations.delete(conversation_id)
        if not deleted:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")
