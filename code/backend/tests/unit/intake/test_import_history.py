"""Unit tests for the staged Gmail import use-cases (FR-02 / ADR-014).

Covers the three stages over in-memory fakes (no network, no DB):
- :class:`LoadGmailBatch` — stages threads, dedupes, pages, reports done;
- :class:`TriageImportedBatch` — classifies pending rows and finalizes the cursor
  when nothing relevant remains;
- :class:`AnalyzeImportedBatch` — **consolidates** a relevant thread into a chat
  conversation (one directioned message per email) + runs extraction only, deduping
  on re-run and finalizing the cursor when done;
- :class:`GetImportStatus` — returns the per-stage counts.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from features.extraction.application.use_cases.extract_opportunity import (
    ExtractOpportunity,
)
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.application.use_cases.import_history import (
    AnalyzeImportedBatch,
    GetImportStatus,
    LoadGmailBatch,
    TriageImportedBatch,
)
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from shared.llm.adapters.fake import FakeLLM
from shared.mail.adapters.fake import FakeMail
from shared.mail.port import RawMail, RawThread, RawThreadMessage
from tests.fakes.extraction_fakes import InMemoryExtractionRepository
from tests.fakes.import_fakes import (
    InMemoryImportedEmailStore,
    InMemoryMailCursorStore,
)
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

_BASE = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


def _recruitment_json() -> str:
    return json.dumps(
        {"is_recruitment": True, "category": "recruitment", "confidence": 0.9}
    )


def _invoice_json() -> str:
    return json.dumps(
        {"is_recruitment": False, "category": "invoice", "confidence": 0.97}
    )


def _extraction_json() -> str:
    return json.dumps(
        {"hiring_company": "Globex", "role_title": "Staff Engineer", "summary": "A role."}
    )


def _raw(i: int, body: str = "A role for you") -> RawMail:
    """A single message — FakeMail wraps each as a one-message thread for fetch_page."""
    return RawMail(
        external_id=f"g-{i}",
        from_address=f"rec{i}@talent.example",
        subject="Subject",
        body=body,
        received_at=_BASE + timedelta(minutes=i),
    )


def _thread(
    i: int, body: str = "We have a role", *, messages: list[RawThreadMessage] | None = None
) -> RawThread:
    msgs = messages or [
        RawThreadMessage(
            external_id=f"m-{i}-1",
            direction="inbound",
            from_address=f"rec{i}@talent.example",
            body=body,
            sent_at=_BASE + timedelta(minutes=i),
        )
    ]
    return RawThread(
        thread_id=f"t-{i}",
        subject="Subject",
        from_address=f"rec{i}@talent.example",
        received_at=msgs[-1].sent_at,
        preview=body,
        messages=msgs,
    )


# --- Stage 1: Load ---------------------------------------------------------


class TestLoad:
    async def test_stages_threads_and_reports_done_when_target_reached(self) -> None:
        mail = FakeMail(messages=[_raw(i) for i in range(5)])  # wrapped as threads
        store = InMemoryImportedEmailStore()
        result = await LoadGmailBatch(mail=mail, store=store).execute(limit=2)
        assert result.loaded == 2
        assert result.done is True
        assert (await store.counts()).pending == 2

    async def test_pages_across_batches_and_dedupes(self) -> None:
        mail = FakeMail(messages=[_raw(i) for i in range(30)])
        store = InMemoryImportedEmailStore()
        uc = LoadGmailBatch(mail=mail, store=store)

        first = await uc.execute(limit=30)
        assert first.loaded == 25
        assert first.done is False

        second = await uc.execute(limit=30, page_token=first.next_page_token)
        assert second.loaded == 30
        assert second.done is True

        again = await uc.execute(limit=30, page_token=None)
        assert again.loaded == 30  # idempotent
        assert (await store.counts()).total == 30


# --- Stage 2: Triage -------------------------------------------------------


class TestTriage:
    async def test_marks_relevant_and_not_relevant(self) -> None:
        store = InMemoryImportedEmailStore()
        await store.store_pending([_thread(1, "We have a role"), _thread(2, "Invoice")])
        cursor = InMemoryMailCursorStore()
        # Recency order: t-2 then t-1.
        llm = FakeLLM(responses=[_invoice_json(), _recruitment_json()])
        uc = TriageImportedBatch(store, ClassifyRelevance(llm=llm), cursor)

        result = await uc.execute(batch_size=10)

        assert result.counts.relevant == 1
        assert result.counts.not_relevant == 1
        assert result.counts.pending == 0
        assert result.done is False  # a relevant row still to analyze
        assert cursor.sets == []

    async def test_finalizes_cursor_when_nothing_relevant(self) -> None:
        store = InMemoryImportedEmailStore()
        await store.store_pending([_thread(1, "Invoice"), _thread(2, "Newsletter")])
        cursor = InMemoryMailCursorStore()
        llm = FakeLLM(responses=[_invoice_json(), _invoice_json()])
        uc = TriageImportedBatch(store, ClassifyRelevance(llm=llm), cursor)

        result = await uc.execute(batch_size=10)

        assert result.counts.not_relevant == 2
        assert result.done is True
        assert cursor.sets == [str(int((_BASE + timedelta(minutes=2)).timestamp()))]


# --- Stage 3: Analyze (consolidate + extract) ------------------------------


def _make_analyze(
    store: InMemoryImportedEmailStore,
    cursor: InMemoryMailCursorStore,
) -> tuple[AnalyzeImportedBatch, InMemoryConversationRepository, InMemoryMessageRepository]:
    contacts = InMemoryContactRepository()
    conversations = InMemoryConversationRepository()
    messages = InMemoryMessageRepository()
    stage_events = InMemoryStageEventRepository()
    append = AppendMessage(conversations=conversations, messages=messages)
    capture = CaptureMessage(
        contacts=contacts,
        conversations=conversations,
        append_message=append,
        create_conversation=CreateConversation(
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
        ),
    )
    extract = ExtractOpportunity(
        llm=FakeLLM(responses=[_extraction_json() for _ in range(6)]),
        extractions=InMemoryExtractionRepository(),
    )
    uc = AnalyzeImportedBatch(
        store=store,
        messages=messages,
        capture=capture,
        append_message=append,
        extract=extract,
        cursor_store=cursor,
    )
    return uc, conversations, messages


class TestAnalyze:
    async def test_decomposes_thread_into_directioned_chat(self) -> None:
        store = InMemoryImportedEmailStore()
        # A two-message thread: recruiter inbound, then my outbound reply.
        await store.store_pending(
            [
                _thread(
                    1,
                    messages=[
                        RawThreadMessage(
                            "m1", "inbound", "rec@globex.example",
                            "We have a Staff Engineer role.", _BASE,
                        ),
                        RawThreadMessage(
                            "m2", "outbound", "me@gmail.com",
                            "Thanks, tell me more!", _BASE + timedelta(minutes=5),
                        ),
                    ],
                )
            ]
        )
        rows = await store.next_pending(10)
        await store.mark(rows[0].id, "relevant")

        cursor = InMemoryMailCursorStore()
        uc, conversations, messages = _make_analyze(store, cursor)
        result = await uc.execute(batch_size=1)

        assert conversations.count() == 1  # one conversation for the whole thread
        stored = messages.all_messages()
        assert len(stored) == 2  # decomposed: one row per email
        directions = {m.external_id: m.direction.value for m in stored}
        assert directions == {"m1": "inbound", "m2": "outbound"}
        assert result.counts.analyzed == 1
        assert result.done is True
        assert cursor.sets == [str(int((_BASE + timedelta(minutes=5)).timestamp()))]

    async def test_rerun_does_not_duplicate(self) -> None:
        store = InMemoryImportedEmailStore()
        await store.store_pending([_thread(1, "We have a role")])
        rows = await store.next_pending(10)
        await store.mark(rows[0].id, "relevant")
        cursor = InMemoryMailCursorStore()
        uc, conversations, messages = _make_analyze(store, cursor)

        await uc.execute(batch_size=1)
        # Re-mark relevant and run again: messages already exist → no duplicates.
        await store.mark(rows[0].id, "relevant")
        await uc.execute(batch_size=1)

        assert conversations.count() == 1
        assert len(messages.all_messages()) == 1

    async def test_promote_sets_sent_at_to_email_real_date_not_ingest(self) -> None:
        # FR-02: on promote, message.sent_at = the email's real date (internalDate),
        # NEVER the ingest/sync time. Use distinctly-past dates and assert each stored
        # message keeps its own source date.
        m1_date = datetime(2026, 1, 10, 8, 0, tzinfo=UTC)  # a month before _BASE
        m2_date = datetime(2026, 1, 12, 9, 30, tzinfo=UTC)
        store = InMemoryImportedEmailStore()
        await store.store_pending(
            [
                _thread(
                    9,
                    messages=[
                        RawThreadMessage(
                            "old-1", "inbound", "rec@globex.example",
                            "We have a role.", m1_date,
                        ),
                        RawThreadMessage(
                            "old-2", "outbound", "me@gmail.com",
                            "Thanks!", m2_date,
                        ),
                    ],
                )
            ]
        )
        rows = await store.next_pending(10)
        await store.mark(rows[0].id, "relevant")
        cursor = InMemoryMailCursorStore()
        uc, _conversations, messages = _make_analyze(store, cursor)

        await uc.execute(batch_size=1)

        by_id = {m.external_id: m.sent_at for m in messages.all_messages()}
        assert by_id == {"old-1": m1_date, "old-2": m2_date}

    async def test_single_message_fallback_uses_received_at(self) -> None:
        # A thread with no decomposed messages falls back to one inbound row dated at
        # the thread's received_at (the real date), not ingest time.
        received = datetime(2026, 2, 3, 7, 15, tzinfo=UTC)
        store = InMemoryImportedEmailStore()
        thread = RawThread(
            thread_id="t-solo",
            subject="Subject",
            from_address="rec@globex.example",
            received_at=received,
            preview="We have a role",
            messages=[],  # no decomposed messages → fallback path
        )
        await store.store_pending([thread])
        rows = await store.next_pending(10)
        await store.mark(rows[0].id, "relevant")
        cursor = InMemoryMailCursorStore()
        uc, _conversations, messages = _make_analyze(store, cursor)

        await uc.execute(batch_size=1)

        stored = messages.all_messages()
        assert len(stored) == 1
        assert stored[0].sent_at == received


# --- Status ----------------------------------------------------------------


class TestStatus:
    async def test_returns_counts(self) -> None:
        store = InMemoryImportedEmailStore()
        await store.store_pending([_thread(1), _thread(2), _thread(3)])
        counts = await GetImportStatus(store).execute()
        assert counts.total == 3
        assert counts.pending == 3
        assert counts.done is False
