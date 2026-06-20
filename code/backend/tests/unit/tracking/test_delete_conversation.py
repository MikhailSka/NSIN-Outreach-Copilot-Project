"""Unit tests for the DeleteConversation use-case (FR-18).

Against the in-memory fake: deleting an existing conversation removes it; deleting a
missing one raises NotFoundError (→ 404). The DB cascade that removes child rows is
verified separately in the integration suite (the fake holds only conversations).
"""

from uuid import uuid4

import pytest

from features.tracking.application.use_cases.delete_conversation import (
    DeleteConversation,
)
from features.tracking.domain.models import Conversation
from shared.db.enums import Channel
from shared.errors import NotFoundError
from tests.fakes.tracking_fakes import InMemoryConversationRepository

pytestmark = pytest.mark.asyncio


class TestDeleteConversation:
    async def test_deletes_existing_conversation(self) -> None:
        repo = InMemoryConversationRepository()
        conv = await repo.add(Conversation(contact_id=uuid4(), channel=Channel.email))
        assert conv.id is not None

        await DeleteConversation(conversations=repo).execute(conv.id)

        assert await repo.get(conv.id) is None

    async def test_missing_conversation_raises_not_found(self) -> None:
        repo = InMemoryConversationRepository()
        with pytest.raises(NotFoundError):
            await DeleteConversation(conversations=repo).execute(uuid4())
