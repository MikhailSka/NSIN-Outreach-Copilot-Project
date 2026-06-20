"""Staged Gmail history-import use-cases (FR-02 / ADR-014).

The history import is split into three stages, each run in small **client-driven
batches** so every request is short and bounded regardless of model speed (universal
across a slow local Ollama and a fast Gemini), and so an accurate progress bar can be
derived from durable per-row status:

1. :class:`LoadGmailBatch` — fetch one page of the most-recent **threads**, each
   decomposed into directioned messages, and store them (status ``pending``). No AI.
2. :class:`TriageImportedBatch` — classify a batch of ``pending`` rows job-vs-not with
   a **cheap** model → ``relevant`` / ``not_relevant``.
3. :class:`AnalyzeImportedBatch` — **consolidate** each relevant thread into a chat
   conversation (one ``message`` row per email, inbound/outbound) and run
   **extraction only** (job/status/info). Company research + draft are separate
   on-demand actions, NOT run here.

When triage/analyze leave nothing pending or relevant, the import is **done** and the
poll cursor is set (the newest loaded message) so incremental sync resumes after the
imported history. Stages are **resumable**: re-running continues from the rows that
remain. :class:`GetImportStatus` returns the per-stage counts for the progress bar.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from uuid import UUID

from features.extraction.application.use_cases.extract_opportunity import (
    ExtractOpportunity,
)
from features.intake.application.ports.outbound import (
    ImportCounts,
    ImportedEmail,
    ImportedEmailStore,
    ImportedMessage,
    MailCursorStore,
)
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.domain.rules import should_include
from features.tracking.application.ports.outbound import MessageRepository
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.domain.models import Contact
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType, Channel, Direction, MessageSource
from shared.mail.port import MailPort

logger = logging.getLogger(__name__)


def _preview(text: str, length: int = 140) -> str:
    """A one-line snippet of a body for logs (whitespace flattened, truncated)."""
    flat = " ".join(text.split())
    return flat[:length] + ("…" if len(flat) > length else "")


# The relevance gate only needs the start of a message to decide recruitment-or-not;
# cap the text sent to it so a long newsletter doesn't bloat (or time out) the call.
_TRIAGE_BODY_CHARS = 3000

# Extraction is the heaviest import step; cap the text it processes so one very long
# thread can't make a single request exceed the HTTP timeout on a slow local model.
_ANALYZE_BODY_CHARS = 8000

# Per-stage batch sizes. Load is cheap I/O so it takes a whole Gmail page; triage and
# analyze each do LLM work, so they run ONE message per request — that keeps every
# request short enough to finish within the HTTP timeout even on a slow local model
# (≈ minutes/inference), and lets the progress bar advance per message rather than
# freezing until a big batch completes. A faster provider just churns through the
# single-message requests quickly. Callers may override the batch size.
LOAD_BATCH = 25
TRIAGE_BATCH = 1
ANALYZE_BATCH = 1


@dataclass(frozen=True, slots=True)
class LoadResult:
    """Outcome of one Stage-1 (Load) batch."""

    loaded: int
    target: int
    next_page_token: str | None
    done: bool


@dataclass(frozen=True, slots=True)
class StageResult:
    """Outcome of one Stage-2/3 batch: how many it processed + the live counts."""

    processed: int
    counts: ImportCounts
    done: bool


class LoadGmailBatch:
    """Stage 1: fetch one page of recent mail and stage it raw (no AI)."""

    def __init__(self, mail: MailPort, store: ImportedEmailStore) -> None:
        self._mail = mail
        self._store = store

    async def execute(
        self, *, limit: int, page_token: str | None = None
    ) -> LoadResult:
        loaded = (await self._store.counts()).total
        if loaded >= limit:
            return LoadResult(loaded, limit, None, True)
        page_size = min(LOAD_BATCH, limit - loaded)
        threads, next_token = await self._mail.fetch_page(page_token, page_size)
        stored = await self._store.store_pending(threads)
        loaded = (await self._store.counts()).total
        done = loaded >= limit or next_token is None
        logger.info(
            "import.load page_size=%d fetched=%d stored=%d loaded=%d/%d done=%s",
            page_size, len(threads), stored, loaded, limit, done,
        )
        for thread in threads:
            logger.info(
                "import.load.thread id=%s from=%r subj=%r msgs=%d | %s",
                thread.thread_id, thread.from_address, thread.subject,
                len(thread.messages), _preview(thread.preview),
            )
        return LoadResult(loaded, limit, None if done else next_token, done)


class TriageImportedBatch:
    """Stage 2: classify a batch of pending rows (relevant / not_relevant)."""

    def __init__(
        self,
        store: ImportedEmailStore,
        classify: ClassifyRelevance,
        cursor_store: MailCursorStore,
    ) -> None:
        self._store = store
        self._classify = classify
        self._cursor_store = cursor_store

    async def execute(self, *, batch_size: int = TRIAGE_BATCH) -> StageResult:
        rows = await self._store.next_pending(batch_size)
        classified = 0
        for row in rows:
            # Pass the row's event date so the recorded ``filter`` action buckets on the
            # real email date, not triage time (FR-13 / ADR-016).
            result = await self._classify.execute(
                message_body=row.body[:_TRIAGE_BODY_CHARS],
                sender=row.from_address,
                subject=row.subject,
                occurred_at=row.received_at,
            )
            # In BULK import, a *failed* classify (the FR-04 include-by-default
            # fallback, ``classified_by="unavailable"`` — e.g. the provider is rate-
            # limited) must NOT flood the pipeline with false positives. Leave the row
            # PENDING so a later batch retries it instead of marking it relevant.
            if result.classified_by == "unavailable":
                logger.warning(
                    "import.triage id=%s from=%r — classifier unavailable, left pending",
                    row.external_id, row.from_address,
                )
                continue
            status = "relevant" if should_include(result) else "not_relevant"
            await self._store.mark(row.id, status)
            classified += 1
            logger.info(
                "import.triage id=%s from=%r subj=%r body_len=%d → %s "
                "(recruit=%s cat=%s conf=%.2f) | %s",
                row.external_id, row.from_address, row.subject, len(row.body),
                status, result.is_recruitment, result.category.value,
                result.confidence, _preview(row.body),
            )
        counts = await self._store.counts()
        if counts.done:
            await self._cursor_store.set(await self._store.newest_cursor())
        # ``processed`` counts only rows given a definitive verdict; 0 with rows left
        # pending tells the caller the classifier is down (stop, don't loop forever).
        return StageResult(classified, counts, counts.done)


class AnalyzeImportedBatch:
    """Stage 3: consolidate relevant threads into chat conversations + extract.

    For each relevant thread: open (or attach to) a conversation and store **each
    thread email as its own directioned ``message`` row** — inbound ("from them") /
    outbound ("from me") — so it renders as a chat; then run **extraction only**
    (job / status / info from the email). Company research and draft are deliberately
    NOT run here — they are separate on-demand actions (FR-06 / FR-07). Idempotent:
    messages already stored are skipped and an existing conversation is reused, so a
    re-run never duplicates.
    """

    def __init__(
        self,
        store: ImportedEmailStore,
        messages: MessageRepository,
        capture: CaptureMessage,
        append_message: AppendMessage,
        extract: ExtractOpportunity,
        cursor_store: MailCursorStore,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._store = store
        self._messages = messages
        self._capture = capture
        self._append_message = append_message
        self._extract = extract
        self._cursor_store = cursor_store
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        # ``extract`` is recorded by ExtractOpportunity itself; here we record the
        # ``import`` value event for each newly-stored thread message.
        self._recorder = recorder

    async def execute(self, *, batch_size: int = ANALYZE_BATCH) -> StageResult:
        rows = await self._store.next_relevant(batch_size)
        for row in rows:
            conversation_id = await self._consolidate(row)
            await self._store.mark(row.id, "analyzed", conversation_id)
        counts = await self._store.counts()
        if counts.done:
            await self._cursor_store.set(await self._store.newest_cursor())
        return StageResult(len(rows), counts, counts.done)

    async def _consolidate(self, row: ImportedEmail) -> UUID:
        """Build/attach the conversation, append each message with its direction,
        then run extraction only."""
        thread = self._thread_messages(row)
        contact = Contact(email=row.from_address or None, name=None)

        # Find an existing conversation if any of these messages was already imported,
        # and the set of messages not yet stored (idempotent re-run).
        conversation_id: UUID | None = None
        new_messages: list[ImportedMessage] = []
        for message in thread:
            stored = await self._messages.get_by_external_id(message.external_id)
            if stored is None:
                new_messages.append(message)
            elif conversation_id is None and stored.conversation_id is not None:
                conversation_id = stored.conversation_id

        rest = new_messages
        if conversation_id is None and new_messages:
            # Open the conversation from the first new message (with its direction).
            first = new_messages[0]
            conversation_id = await self._capture.execute(
                contact=contact,
                channel=Channel.email,
                body=first.body,
                sent_at=first.sent_at,
                source=MessageSource.email,
                direction=Direction(first.direction),
                external_id=first.external_id,
            )
            # ``import`` value event for the opening message, on its event date.
            await self._record_import(conversation_id, first.sent_at)
            rest = new_messages[1:]
        if conversation_id is None:
            # Everything was already stored (or empty) but no conversation found —
            # open one from the preview so the row still maps to a conversation.
            conversation_id = await self._capture.execute(
                contact=contact,
                channel=Channel.email,
                body=row.body[:_ANALYZE_BODY_CHARS],
                sent_at=row.received_at,
                source=MessageSource.email,
                external_id=row.external_id,
            )
            await self._record_import(conversation_id, row.received_at)
            rest = []

        for message in rest:
            await self._append_message.execute(
                conversation_id=conversation_id,
                body=message.body,
                direction=Direction(message.direction),
                channel=Channel.email,
                source=MessageSource.email,
                sent_at=message.sent_at,
                external_id=message.external_id,
            )
            # Each appended thread message is another ``import``, on its event date. Only
            # not-yet-stored messages reach here (idempotent re-run), so no double-count.
            await self._record_import(conversation_id, message.sent_at)

        # Extract structured fields from the counterparty's (inbound) content only —
        # no research, no draft (those are on-demand).
        inbound_text = (
            "\n\n".join(m.body for m in thread if m.direction == "inbound") or row.body
        )
        await self._extract.execute(
            conversation_id=conversation_id,
            source_message_id=None,
            message_body=inbound_text[:_ANALYZE_BODY_CHARS],
            sender_email=row.from_address,
            force=True,
        )
        logger.info(
            "import.consolidate thread=%s from=%r msgs=%d → conversation=%s",
            row.external_id, row.from_address, len(thread), conversation_id,
        )
        return conversation_id

    async def _record_import(self, conversation_id: UUID, occurred_at) -> None:  # noqa: ANN001
        """Record one ``import`` value event for a newly-stored thread message.

        ``occurred_at`` is the message's source/event date (its ``sent_at`` /
        ``received_at``), so a back-imported month-old thread buckets in its real period.
        Best-effort — a recorder failure never breaks the import (FR-13 / ADR-016).
        """
        await record_action_safely(
            self._recorder,
            ActionEventType.import_,
            occurred_at=occurred_at,
            conversation_id=conversation_id,
        )

    @staticmethod
    def _thread_messages(row: ImportedEmail) -> list[ImportedMessage]:
        """The thread's messages oldest-first; a single inbound fallback when absent."""
        if row.messages:
            return sorted(row.messages, key=lambda m: m.sent_at)
        return [
            ImportedMessage(
                external_id=row.external_id,
                direction="inbound",
                from_address=row.from_address,
                body=row.body,
                sent_at=row.received_at,
            )
        ]


class GetImportStatus:
    """The per-stage counts that drive the progress bar (no side effects)."""

    def __init__(self, store: ImportedEmailStore) -> None:
        self._store = store

    async def execute(self) -> ImportCounts:
        return await self._store.counts()
