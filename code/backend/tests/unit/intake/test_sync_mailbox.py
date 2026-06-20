"""Unit tests for the SyncMailbox use-case (FR-02 incremental sync + ADR-014 cursor).

SyncMailbox wraps PollAndCapture with the persisted poll cursor: read the stored
cursor, poll *after* it, then persist the new cursor returned by the poll. A poll
failure (``ProviderError``) propagates and must NOT advance the stored cursor (FR-02
#3: surfaced, never swallowed). All tests use ``FakeMail`` + ``FakeLLM`` + the
in-memory tracking fakes + an in-memory cursor store — no network, no database.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

import pytest

from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.application.use_cases.poll_and_capture import PollAndCapture
from features.intake.application.use_cases.sync_mailbox import SyncMailbox
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from shared.errors import ProviderError
from shared.llm.adapters.fake import FakeLLM
from shared.mail.adapters.fake import FakeMail
from shared.mail.port import RawMail
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


class _InMemoryCursorStore:
    """Implements the intake ``MailCursorStore`` Protocol in memory."""

    def __init__(self, cursor: str | None = None) -> None:
        self._cursor = cursor
        self.sets: list[str | None] = []

    async def get(self) -> str | None:
        return self._cursor

    async def set(self, cursor: str | None) -> None:
        self._cursor = cursor
        self.sets.append(cursor)


class _RecordingRunner:
    def __init__(self) -> None:
        self.conversation_ids: list[UUID] = []

    async def run(self, *, conversation_id: UUID) -> object:
        self.conversation_ids.append(conversation_id)
        return object()


def _recruitment_json() -> str:
    return json.dumps(
        {"is_recruitment": True, "category": "recruitment", "confidence": 0.9}
    )


def _raw(external_id: str) -> RawMail:
    return RawMail(
        external_id=external_id,
        from_address="rec@talent.example",
        subject="A role for you",
        body="We have a Staff Engineer role for you.",
        received_at=_NOW,
    )


def _poll_and_capture(mail: FakeMail) -> PollAndCapture:
    contacts = InMemoryContactRepository()
    conversations = InMemoryConversationRepository()
    messages = InMemoryMessageRepository()
    stage_events = InMemoryStageEventRepository()
    capture = CaptureMessage(
        contacts=contacts,
        conversations=conversations,
        append_message=AppendMessage(conversations=conversations, messages=messages),
        create_conversation=CreateConversation(
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
        ),
    )
    return PollAndCapture(
        mail=mail,
        messages=messages,
        classify=ClassifyRelevance(llm=FakeLLM(responses=[_recruitment_json()])),
        capture=capture,
        runner=_RecordingRunner(),
    )


class TestIncrementalSync:
    async def test_reads_stored_cursor_and_polls_after_it(self) -> None:
        mail = FakeMail(messages=[_raw("g-1")], cursor="200")
        store = _InMemoryCursorStore(cursor="100")
        sync = SyncMailbox(cursor_store=store, poll=_poll_and_capture(mail))

        await sync.execute()

        # The stored cursor was passed to the poll, with NO limit (incremental).
        assert mail.poll_calls == ["100"]
        assert mail.limit_calls == [None]

    async def test_persists_new_cursor(self) -> None:
        mail = FakeMail(messages=[_raw("g-1")], cursor="200")
        store = _InMemoryCursorStore(cursor="100")
        sync = SyncMailbox(cursor_store=store, poll=_poll_and_capture(mail))

        result = await sync.execute()

        assert result.captured == 1
        assert store.sets == ["200"]
        assert await store.get() == "200"


class TestFailureLeavesCursor:
    async def test_poll_failure_propagates_and_cursor_unchanged(self) -> None:
        mail = FakeMail(fail=True)
        store = _InMemoryCursorStore(cursor="100")
        sync = SyncMailbox(cursor_store=store, poll=_poll_and_capture(mail))

        with pytest.raises(ProviderError):
            await sync.execute()

        # The failure surfaced before any cursor write — stored cursor untouched.
        assert store.sets == []
        assert await store.get() == "100"
