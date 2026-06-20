"""Unit tests for the PollAndCapture use-case (FR-02 auto-capture + FR-04 wiring).

PollAndCapture is the seam that turns a polled mailbox into tracked conversations.
For each raw mail it:

1. **Idempotency (FR-02 / FR-04):** if a message with the same ``external_id`` was
   already ingested, it is skipped — no re-classify, no duplicate.
2. **Classify (FR-04):** otherwise the relevance gate runs over the body.
3. **Capture or discard:** a recruitment (or borderline) verdict is captured via
   ``CaptureMessage`` (opening/attaching a conversation) and the synchronous
   pipeline is run for it; a confident non-recruitment verdict (spam/ads) is simply
   read and discarded — nothing is stored and the pipeline is NOT run.

A ``ProviderError`` from the mail adapter (auth expired / poll failed) propagates so
the failure is surfaced, never silent (FR-02 error scenario).

All tests use ``FakeMail`` + ``FakeLLM`` + the in-memory tracking fakes + a recording
fake ``PipelineRunner`` — no live model, no network, no database.
"""

import json
from datetime import UTC, datetime
from uuid import UUID

import pytest

# Production modules under test — do not exist yet (RED).
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.application.use_cases.poll_and_capture import (
    PollAndCapture,
    PollResult,
    SyncProgressReport,
)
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


# ---------------------------------------------------------------------------
# Scripted LLM verdicts (classifier output)
# ---------------------------------------------------------------------------


def _recruitment_json(**overrides: object) -> str:
    base: dict = {"is_recruitment": True, "category": "recruitment", "confidence": 0.9}
    base.update(overrides)
    return json.dumps(base)


def _invoice_json(**overrides: object) -> str:
    base: dict = {"is_recruitment": False, "category": "invoice", "confidence": 0.97}
    base.update(overrides)
    return json.dumps(base)


# ---------------------------------------------------------------------------
# Recording pipeline runner
# ---------------------------------------------------------------------------


class _RecordingRunner:
    """Implements the PollAndCapture ``PipelineRunner`` Protocol.

    Records each ``conversation_id`` it was asked to run so tests can assert the
    pipeline fired exactly for the captured (recruitment) conversation.
    """

    def __init__(self) -> None:
        self.conversation_ids: list[UUID] = []

    async def run(self, *, conversation_id: UUID) -> object:
        self.conversation_ids.append(conversation_id)
        return object()


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _raw(external_id: str, body: str, *, from_address: str = "rec@talent.example") -> RawMail:
    return RawMail(
        external_id=external_id,
        from_address=from_address,
        subject="A subject",
        body=body,
        received_at=_NOW,
    )


def _make(
    *,
    mail: FakeMail,
    llm: FakeLLM,
    contacts: InMemoryContactRepository,
    conversations: InMemoryConversationRepository,
    messages: InMemoryMessageRepository,
    stage_events: InMemoryStageEventRepository,
    runner: _RecordingRunner,
) -> PollAndCapture:
    create_conversation = CreateConversation(
        contacts=contacts,
        conversations=conversations,
        messages=messages,
        stage_events=stage_events,
    )
    append_message = AppendMessage(conversations=conversations, messages=messages)
    capture = CaptureMessage(
        contacts=contacts,
        conversations=conversations,
        append_message=append_message,
        create_conversation=create_conversation,
    )
    return PollAndCapture(
        mail=mail,
        messages=messages,
        classify=ClassifyRelevance(llm=llm),
        capture=capture,
        runner=runner,
    )


# ---------------------------------------------------------------------------
# Recruitment → capture + pipeline
# ---------------------------------------------------------------------------


class TestRecruitmentCaptured:
    async def test_one_captured(self) -> None:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        mail = FakeMail(
            messages=[_raw("g-1", "We have a Staff Engineer role for you.")],
            cursor="cursor-2",
        )
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )

        result = await uc.execute(cursor=None)

        assert isinstance(result, PollResult)
        assert result.captured == 1
        assert result.discarded == 0
        assert result.skipped == 0

    async def test_runner_called_with_new_conversation_id(self) -> None:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        mail = FakeMail(messages=[_raw("g-1", "We have a role for you.")])
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )

        await uc.execute(cursor=None)

        assert len(runner.conversation_ids) == 1
        created = conversations.all_conversations()
        assert len(created) == 1
        assert runner.conversation_ids[0] == created[0].id

    async def test_conversation_and_message_exist(self) -> None:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        mail = FakeMail(messages=[_raw("g-1", "We have a role for you.")])
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )

        await uc.execute(cursor=None)

        assert conversations.count() == 1
        stored = messages.all_messages()
        assert len(stored) == 1
        assert stored[0].conversation_id is not None
        assert stored[0].external_id == "g-1"
        assert stored[0].body == "We have a role for you."

    async def test_new_cursor_returned(self) -> None:
        runner = _RecordingRunner()
        mail = FakeMail(
            messages=[_raw("g-1", "We have a role for you.")],
            cursor="cursor-9",
        )
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=InMemoryContactRepository(),
            conversations=InMemoryConversationRepository(),
            messages=InMemoryMessageRepository(),
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )

        result = await uc.execute(cursor="cursor-1")
        assert result.new_cursor == "cursor-9"


# ---------------------------------------------------------------------------
# Invoice (non-recruitment) → discarded, nothing stored, no pipeline
# ---------------------------------------------------------------------------


class TestNonRecruitmentDiscarded:
    async def test_one_discarded(self) -> None:
        runner = _RecordingRunner()
        messages = InMemoryMessageRepository()
        conversations = InMemoryConversationRepository()
        mail = FakeMail(messages=[_raw("inv-1", "Invoice #4242 is due on the 30th.")])
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_invoice_json()]),
            contacts=InMemoryContactRepository(),
            conversations=conversations,
            messages=messages,
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )

        result = await uc.execute(cursor=None)

        assert result.discarded == 1
        assert result.captured == 0
        assert result.skipped == 0

    async def test_nothing_stored_and_no_conversation(self) -> None:
        runner = _RecordingRunner()
        messages = InMemoryMessageRepository()
        conversations = InMemoryConversationRepository()
        mail = FakeMail(messages=[_raw("inv-1", "Invoice #4242 is due.")])
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_invoice_json()]),
            contacts=InMemoryContactRepository(),
            conversations=conversations,
            messages=messages,
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )

        await uc.execute(cursor=None)

        # A non-recruitment message is read and discarded — never stored.
        assert messages.count() == 0
        # No conversation opened for a discarded message either.
        assert conversations.count() == 0

    async def test_runner_not_called(self) -> None:
        runner = _RecordingRunner()
        mail = FakeMail(messages=[_raw("inv-1", "Invoice #4242 is due.")])
        uc = _make(
            mail=mail,
            llm=FakeLLM(responses=[_invoice_json()]),
            contacts=InMemoryContactRepository(),
            conversations=InMemoryConversationRepository(),
            messages=InMemoryMessageRepository(),
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )

        await uc.execute(cursor=None)

        assert runner.conversation_ids == []


# ---------------------------------------------------------------------------
# Mixed batch + idempotency on re-run
# ---------------------------------------------------------------------------


class TestIdempotentRerun:
    async def test_rerun_skips_all(self) -> None:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        raws = [
            _raw("g-1", "We have a Staff Engineer role.", from_address="rec@a.example"),
            _raw("inv-1", "Invoice #4242 is due.", from_address="billing@b.example"),
        ]
        # Both polls return the SAME external_ids. The classifier scripts the first
        # batch (recruitment, invoice); the second run must skip before classifying.
        first_llm = FakeLLM(responses=[_recruitment_json(), _invoice_json()])

        uc1 = _make(
            mail=FakeMail(messages=raws),
            llm=first_llm,
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )
        first = await uc1.execute(cursor=None)
        assert first.captured == 1
        assert first.discarded == 1
        assert first.skipped == 0

        # Only the captured recruitment message was stored; the invoice was discarded.
        assert messages.count() == 1
        msgs_after_first = messages.count()
        convs_after_first = conversations.count()
        runner_after_first = len(runner.conversation_ids)

        # Re-run over the SAME ids with the SAME repositories. The recruitment message
        # is stored, so it is skipped (idempotent by external_id) BEFORE classifying;
        # the invoice was never stored, so it alone is re-classified — hence the
        # second LLM scripts only the invoice verdict.
        second_llm = FakeLLM(responses=[_invoice_json()])
        uc2 = _make(
            mail=FakeMail(messages=raws),
            llm=second_llm,
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )
        second = await uc2.execute(cursor=None)

        assert second.skipped == 1
        assert second.captured == 0
        assert second.discarded == 1
        # No new messages / conversations / pipeline runs.
        assert messages.count() == msgs_after_first
        assert conversations.count() == convs_after_first
        assert len(runner.conversation_ids) == runner_after_first
        # The skip path must not call the classifier for the already-stored
        # recruitment message; only the (never-stored) invoice is re-classified.
        assert len(second_llm.calls) == 1


# ---------------------------------------------------------------------------
# Auth surfacing — mail poll failure propagates
# ---------------------------------------------------------------------------


class TestAuthSurfacing:
    async def test_poll_failure_raises_provider_error(self) -> None:
        runner = _RecordingRunner()
        uc = _make(
            mail=FakeMail(fail=True),
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=InMemoryContactRepository(),
            conversations=InMemoryConversationRepository(),
            messages=InMemoryMessageRepository(),
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )

        with pytest.raises(ProviderError):
            await uc.execute(cursor=None)


# ---------------------------------------------------------------------------
# Classifier-unavailable verdict is still included (FR-04 recall bias)
# ---------------------------------------------------------------------------


class TestUnavailableIncluded:
    async def test_unavailable_classifier_still_captures(self) -> None:
        """When the classifier is unavailable (provider raises), ClassifyRelevance
        returns its include-by-default verdict, so the message is captured (not
        bucketed) and the pipeline runs — never silently dropped."""

        class _RaisingLLM:
            async def generate(
                self,
                prompt: str,
                *,
                system: str | None = None,
                temperature: float = 0.2,
                max_tokens: int | None = None,
            ) -> str:
                raise ProviderError("LLM down")

        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        capture = CaptureMessage(
            contacts=contacts,
            conversations=conversations,
            append_message=AppendMessage(
                conversations=conversations, messages=messages
            ),
            create_conversation=CreateConversation(
                contacts=contacts,
                conversations=conversations,
                messages=messages,
                stage_events=stage_events,
            ),
        )
        uc = PollAndCapture(
            mail=FakeMail(messages=[_raw("g-1", "Some ambiguous note.")]),
            messages=messages,
            classify=ClassifyRelevance(llm=_RaisingLLM()),
            capture=capture,
            runner=runner,
        )

        result = await uc.execute(cursor=None)

        assert result.captured == 1
        assert result.discarded == 0
        assert len(runner.conversation_ids) == 1


# ---------------------------------------------------------------------------
# Progress callback (ADR-014 background sync) — reports per message
# ---------------------------------------------------------------------------


class TestProgressCallback:
    """The optional ``on_progress`` callback advances once per routed message, carrying
    the running buckets and the up-front total (``found``). It is what lets the ADR-014
    background-sync runner drive the progress store; with no callback (the default) the
    blocking poll path is unchanged (covered by every other test here)."""

    async def test_reports_once_per_message_with_running_totals(self) -> None:
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        raws = [
            _raw("g-1", "We have a Staff Engineer role.", from_address="rec@a.example"),
            _raw("inv-1", "Invoice #4242 is due.", from_address="billing@b.example"),
        ]
        uc = _make(
            mail=FakeMail(messages=raws),
            # recruitment then invoice (routing by call order; one verdict per message).
            llm=FakeLLM(responses=[_recruitment_json(), _invoice_json()]),
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )

        reports: list[SyncProgressReport] = []
        result = await uc.execute(cursor=None, on_progress=reports.append)

        # One report per message, each carrying the up-front total of 2.
        assert len(reports) == 2
        assert all(r.found == 2 for r in reports)
        # processed advances 1 → 2, monotonically, ending at the routed total.
        assert [r.processed for r in reports] == [1, 2]
        # Final tick mirrors the PollResult buckets.
        assert reports[-1].captured == result.captured == 1
        assert reports[-1].discarded == result.discarded == 1
        assert reports[-1].skipped == result.skipped == 0

    async def test_skipped_message_also_reports(self) -> None:
        # Pre-store the message so the re-run skips it; the callback must still fire for
        # the skip (so a sync that's all-already-seen still advances the bar to done).
        contacts = InMemoryContactRepository()
        conversations = InMemoryConversationRepository()
        messages = InMemoryMessageRepository()
        stage_events = InMemoryStageEventRepository()
        runner = _RecordingRunner()
        raws = [_raw("g-1", "We have a role for you.")]

        first = _make(
            mail=FakeMail(messages=raws),
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )
        await first.execute(cursor=None)

        reports: list[SyncProgressReport] = []
        second = _make(
            mail=FakeMail(messages=raws),
            llm=FakeLLM(responses=[]),  # never reached — the message is skipped
            contacts=contacts,
            conversations=conversations,
            messages=messages,
            stage_events=stage_events,
            runner=runner,
        )
        result = await second.execute(cursor=None, on_progress=reports.append)

        assert result.skipped == 1
        assert len(reports) == 1
        assert reports[0].skipped == 1
        assert reports[0].processed == 1
        assert reports[0].found == 1

    async def test_no_callback_is_unchanged(self) -> None:
        # The default (no callback) path must behave exactly as before — no error.
        runner = _RecordingRunner()
        uc = _make(
            mail=FakeMail(messages=[_raw("g-1", "We have a role for you.")]),
            llm=FakeLLM(responses=[_recruitment_json()]),
            contacts=InMemoryContactRepository(),
            conversations=InMemoryConversationRepository(),
            messages=InMemoryMessageRepository(),
            stage_events=InMemoryStageEventRepository(),
            runner=runner,
        )
        result = await uc.execute(cursor=None)
        assert result.captured == 1
