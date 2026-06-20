"""PollAndCapture use-case — email auto-capture wiring (FR-02 + FR-04).

This is the coordination seam that turns a polled mailbox into tracked
conversations. For each message returned by the mail port it applies the
FR-02/FR-04 flow:

1. **Idempotency (FR-02 / FR-04):** if a message with the same ``external_id`` was
   already ingested, skip it — no re-classification, no duplicate. This is what
   makes re-polling the same mailbox safe (FR-02 "never stored twice").
2. **Classify (FR-04):** run the relevance gate over the verbatim body.
   ``ClassifyRelevance`` never raises — an unavailable classifier yields an
   include-by-default verdict — so a possible opportunity is never silently lost.
3. **Capture vs discard:**
   - :func:`should_include` ``True`` (recruitment, or borderline/unclassified) →
     ``CaptureMessage`` opens/attaches a conversation (FR-11 attach-vs-new) and the
     synchronous pipeline runs for that conversation (extract → research → draft).
   - otherwise (a confident non-recruitment verdict — spam/ads) → the message is
     simply read and discarded. Nothing is stored and the pipeline is NOT run, so a
     noisy inbox never bloats the database or burns pipeline work. Only recruitment
     (and borderline) mail becomes a conversation.

A :class:`~shared.errors.ProviderError` raised by the mail port (auth expired /
poll failed) is allowed to propagate — the failure is surfaced to the caller, never
swallowed (FR-02 acceptance #3). Everything else (classify, capture, pipeline) is on
the FR-04 / NFR-04 graceful path.

This use-case lives in ``intake`` but coordinates ``tracking`` (via the injected
``CaptureMessage``) and the orchestrator (via the injected ``PipelineRunner``); the
composition root owns that wiring, so ``intake`` never imports those features.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.domain.rules import should_include
from features.tracking.application.ports.outbound import MessageRepository
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.domain.models import Contact
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType, Channel, MessageSource
from shared.mail.port import MailPort


@runtime_checkable
class PipelineRunner(Protocol):
    """Runs the synchronous per-conversation pipeline (ADR-006).

    The composition root implements this with the
    :class:`~orchestrator.pipeline.PipelineOrchestrator`; unit tests implement it
    with a recording fake. The return value is ignored by ``PollAndCapture`` (the
    pipeline degrades internally and never aborts the poll), hence ``object``.
    """

    async def run(self, *, conversation_id: UUID) -> object: ...


@dataclass(frozen=True, slots=True)
class PollResult:
    """Outcome of one auto-capture poll cycle (FR-02).

    ``captured`` recruitment messages opened/attached a conversation and ran the
    pipeline; ``discarded`` non-recruitment messages were read and thrown away
    (nothing stored); ``skipped`` messages were already ingested (idempotent).
    ``new_cursor`` is the resume point the caller persists for the next poll.
    """

    captured: int
    discarded: int
    skipped: int
    new_cursor: str | None


@dataclass(frozen=True, slots=True)
class SyncProgressReport:
    """A live progress tick emitted per message while a sync runs (FR-02 / ADR-014).

    Passed to the optional ``on_progress`` callback after each message is routed so the
    background runner can advance the in-memory :class:`SyncProgressStore`. ``found`` is
    the total number of messages this cycle has to process (known up-front from the poll
    result); ``processed`` is how many have been routed so far; the three buckets mirror
    :class:`PollResult`. The use-case stays free of any store dependency — it only
    reports — so it remains unit-testable with a recording callback.
    """

    processed: int
    found: int
    captured: int
    discarded: int
    skipped: int


# A progress sink the runner injects to observe per-message progress; ``None`` (the
# default) means "report nothing", keeping the blocking ``POST /intake/poll`` path and
# every existing test/caller unchanged.
ProgressCallback = Callable[[SyncProgressReport], None]


class PollAndCapture:
    """Poll the mailbox and route each new message: capture, discard, or skip."""

    def __init__(
        self,
        mail: MailPort,
        messages: MessageRepository,
        classify: ClassifyRelevance,
        capture: CaptureMessage,
        runner: PipelineRunner,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._mail = mail
        self._messages = messages
        self._classify = classify
        self._capture = capture
        self._runner = runner
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        cursor: str | None = None,
        limit: int | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> PollResult:
        # ``limit`` set → backfill the most-recent N (ADR-014); else incremental from
        # the cursor. A ProviderError here (auth expired / poll failed) propagates:
        # FR-02 #3 requires the failure to be surfaced, not swallowed.
        raws, new_cursor = await self._mail.poll(cursor, limit)

        # The total is known up-front once polled, so the UI can show a determinate bar
        # (``found``). When ``on_progress`` is None (the blocking ``POST /intake/poll``
        # path) nothing is reported and the loop is identical to before.
        found = len(raws)
        captured = 0
        discarded = 0
        skipped = 0

        def _report() -> None:
            if on_progress is not None:
                on_progress(
                    SyncProgressReport(
                        processed=captured + discarded + skipped,
                        found=found,
                        captured=captured,
                        discarded=discarded,
                        skipped=skipped,
                    )
                )

        for raw in raws:
            # 1. Idempotency — already ingested by external_id → skip (no reclassify).
            if await self._messages.get_by_external_id(raw.external_id) is not None:
                skipped += 1
                _report()
                continue

            # 2. Relevance gate (FR-04). Never raises; unavailable → include-by-default.
            # Pass the email's event date so the recorded ``filter`` action buckets on
            # the real message date, not poll time (FR-13 / ADR-016).
            result = await self._classify.execute(
                message_body=raw.body,
                sender=raw.from_address,
                subject=raw.subject,
                occurred_at=raw.received_at,
            )

            # 3a. Recruitment / borderline → capture + run the pipeline.
            if should_include(result):
                conversation_id = await self._capture.execute(
                    contact=Contact(email=raw.from_address, name=None),
                    channel=Channel.email,
                    body=raw.body,
                    sent_at=raw.received_at,
                    source=MessageSource.email,
                    external_id=raw.external_id,
                )
                # An email brought into the tracker is an ``import`` value event,
                # bucketed on the email's date (``received_at``), not poll time. Only
                # newly-captured messages reach here (already-ingested were skipped
                # above), so this never double-records on a re-poll (FR-13 / ADR-016).
                await record_action_safely(
                    self._recorder,
                    ActionEventType.import_,
                    occurred_at=raw.received_at,
                    conversation_id=conversation_id,
                )
                await self._runner.run(conversation_id=conversation_id)
                captured += 1
                _report()
                continue

            # 3b. Confident non-recruitment (spam/ads) → read and discard. Nothing is
            # stored and the pipeline is not run; only the count is incremented.
            discarded += 1
            _report()

        return PollResult(
            captured=captured,
            discarded=discarded,
            skipped=skipped,
            new_cursor=new_cursor,
        )
