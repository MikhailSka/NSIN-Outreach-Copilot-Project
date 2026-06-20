"""Unit tests for the ResetHistory orchestrator use-case (FR-18, op 2).

Against in-memory fakes: reset deletes every conversation, contact, and staged
import row, clears the Gmail poll cursor, and reports the removed counts. Deletion
order (conversations before contacts) and the DB cascade are verified in the
integration suite; here we assert the coordination and the returned counts.

Scenarios:
- Populated state → all three stores emptied, cursor set to None, counts returned.
- Empty state → idempotent no-op (zero counts, cursor cleared).
"""

from datetime import UTC, datetime

import pytest

from features.tracking.domain.models import Contact, Conversation
from orchestrator.reset_history import ResetHistory
from shared.db.enums import Channel
from shared.mail.port import RawThread
from tests.fakes.import_fakes import InMemoryImportedEmailStore, InMemoryMailCursorStore
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
)

pytestmark = pytest.mark.asyncio


def _raw_thread(thread_id: str) -> RawThread:
    return RawThread(
        thread_id=thread_id,
        from_address="ria@goldbridge.example",
        subject="A role",
        preview="preview",
        received_at=datetime.now(UTC),
        messages=(),
    )


class TestResetHistoryPopulated:
    async def _seed(self) -> tuple[
        InMemoryConversationRepository,
        InMemoryContactRepository,
        InMemoryImportedEmailStore,
        InMemoryMailCursorStore,
    ]:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        imported = InMemoryImportedEmailStore()
        cursor = InMemoryMailCursorStore(cursor="999")

        c1 = await contacts.add(Contact(name="Ria", email="ria@goldbridge.example"))
        c2 = await contacts.add(Contact(name="Tom", email="tom@acme.example"))
        await conversations.add(Conversation(contact_id=c1.id, channel=Channel.email))
        await conversations.add(Conversation(contact_id=c2.id, channel=Channel.email))
        await imported.store_pending([_raw_thread("t-1"), _raw_thread("t-2")])
        return conversations, contacts, imported, cursor

    async def test_empties_all_three_stores(self) -> None:
        conversations, contacts, imported, cursor = await self._seed()
        await ResetHistory(conversations, contacts, imported, cursor).execute()
        assert conversations.count() == 0
        assert contacts.count() == 0
        assert (await imported.counts()).total == 0

    async def test_clears_poll_cursor(self) -> None:
        conversations, contacts, imported, cursor = await self._seed()
        await ResetHistory(conversations, contacts, imported, cursor).execute()
        assert await cursor.get() is None
        # The clear was an explicit set(None), recorded by the fake.
        assert cursor.sets[-1] is None

    async def test_returns_removed_counts(self) -> None:
        conversations, contacts, imported, cursor = await self._seed()
        counts = await ResetHistory(
            conversations, contacts, imported, cursor
        ).execute()
        assert counts.conversations == 2
        assert counts.contacts == 2
        assert counts.imported_emails == 2


class TestResetHistoryEmpty:
    async def test_idempotent_noop_on_empty(self) -> None:
        conversations = InMemoryConversationRepository()
        contacts = InMemoryContactRepository()
        imported = InMemoryImportedEmailStore()
        cursor = InMemoryMailCursorStore(cursor=None)

        counts = await ResetHistory(
            conversations, contacts, imported, cursor
        ).execute()
        assert counts.conversations == 0
        assert counts.contacts == 0
        assert counts.imported_emails == 0
        assert await cursor.get() is None
