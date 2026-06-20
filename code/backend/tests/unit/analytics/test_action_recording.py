"""Unit tests for the action-event RECORDING seam (FR-13 / ADR-016).

Every value-bearing action emits one ``action_event`` row through the
``ActionEventRecorder`` port, in the use-case that performs it. These tests drive each
instrumented use-case against in-memory fakes + a ``FakeActionEventRecorder`` and assert:

* performing the action records EXACTLY ONE row of the RIGHT ``action_type``;
* the row carries the EVENT-date ``occurred_at`` (the message's date for capture-linked
  actions; the action moment for AI work with no source date) and the conversation id;
* a re-run where the underlying write is SKIPPED does NOT double-record (idempotency);
* a recorder error does NOT break the action (best-effort / non-fatal, ADR-016).

The companion ``test_compute_analytics`` / ``test_analytics_api`` cover the READ side
(the weighted sum); this file covers the WRITE side.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.ai_edit.application.use_cases.apply_ai_edit import ApplyAiEdit
from features.ai_edit.domain.models import EditOp, EditTarget, PatchOp
from features.drafting.application.use_cases.generate_draft import GenerateDraft
from features.drafting.domain.models import DraftContext
from features.extraction.application.use_cases.extract_opportunity import (
    ExtractOpportunity,
)
from features.extraction.domain.models import Extraction
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.application.use_cases.ingest_paste import IngestPaste
from features.research.application.use_cases.build_brief import BuildBrief
from features.research.application.use_cases.edit_brief import EditBrief
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    ActionEventType,
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
)
from shared.errors import ValidationError
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.analytics_fakes import (
    FakeActionEventRecorder,
    RaisingActionEventRecorder,
)
from tests.fakes.drafting_fakes import InMemoryDraftRepository
from tests.fakes.extraction_fakes import InMemoryExtractionRepository
from tests.fakes.intake_fakes import FakeConversationCreator
from tests.fakes.research_fakes import (
    FakeWebResearch,
    InMemoryResearchBriefRepository,
)
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

_CONV_ID = uuid4()
_MSG_ID = uuid4()


# ---------------------------------------------------------------------------
# JSON fixtures (mirror the per-use-case test fixtures)
# ---------------------------------------------------------------------------


def _extraction_json() -> str:
    return json.dumps(
        {
            "hiring_company": "Globex Corp",
            "recruiter_company": None,
            "is_via_agency": False,
            "role_title": "Staff Engineer",
            "recruiter_name": "Bob",
            "seniority": "senior",
            "employment_type": "perm",
            "location": "Warsaw",
            "remote": "hybrid",
            "compensation": None,
            "tech_stack": ["Python"],
            "key_points": ["Equity"],
            "job_url": None,
            "intent": "new_role",
            "summary": "Staff Engineer at Globex.",
            "confidence": {"role_title": 0.9},
        }
    )


def _brief_json() -> str:
    return json.dumps(
        {
            "company_summary": "Globex builds energy infra.",
            "company_size": "1000-5000",
            "news": [],
            "position_requirements": ["Python"],
            "position_responsibilities": ["Design APIs"],
            "relevance_notes": "Strong match.",
            "fit_flags": [],
        }
    )


def _draft_json() -> str:
    return json.dumps(
        {"body": "Hi, thanks for reaching out about the role.", "included_points": ["Python"]}
    )


def _recruitment_json() -> str:
    return json.dumps(
        {"is_recruitment": True, "category": "recruitment", "confidence": 0.9}
    )


# ===========================================================================
# extract (ExtractOpportunity)
# ===========================================================================


class TestExtractRecording:
    async def test_records_one_extract_row_with_conversation(self) -> None:
        recorder = FakeActionEventRecorder()
        uc = ExtractOpportunity(
            llm=FakeLLM(responses=[_extraction_json()]),
            extractions=InMemoryExtractionRepository(),
            recorder=recorder,
        )
        await uc.execute(
            conversation_id=_CONV_ID, source_message_id=_MSG_ID, message_body="Hi"
        )
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.extract
        assert recorder.events[0].conversation_id == _CONV_ID

    async def test_skipped_reextraction_does_not_record(self) -> None:
        # The edited-guard early-returns the existing record WITHOUT calling the LLM —
        # no work done, so no action_event (idempotency: don't double-record a skip).
        repo = InMemoryExtractionRepository()
        await repo.upsert(
            Extraction(conversation_id=_CONV_ID, edited_by_user=True)
        )
        recorder = FakeActionEventRecorder()
        uc = ExtractOpportunity(
            llm=FakeLLM(responses=[_extraction_json()]),
            extractions=repo,
            recorder=recorder,
        )
        await uc.execute(
            conversation_id=_CONV_ID, source_message_id=None, message_body="Hi", force=False
        )
        assert recorder.events == []

    async def test_recorder_error_does_not_break_extraction(self) -> None:
        recorder = RaisingActionEventRecorder()
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(
            llm=FakeLLM(responses=[_extraction_json()]),
            extractions=repo,
            recorder=recorder,
        )
        # The action still completes and persists despite the recorder raising.
        result = await uc.execute(
            conversation_id=_CONV_ID, source_message_id=_MSG_ID, message_body="Hi"
        )
        assert result.role_title == "Staff Engineer"
        assert await repo.get_by_conversation(_CONV_ID) is not None
        assert recorder.calls == 1  # recording was attempted


# ===========================================================================
# research (BuildBrief)
# ===========================================================================


class TestResearchRecording:
    async def test_records_one_research_row(self) -> None:
        recorder = FakeActionEventRecorder()
        uc = BuildBrief(
            FakeLLM(responses=[_brief_json()]),
            FakeWebResearch(search_results=[], pages={}),
            InMemoryResearchBriefRepository(),
            recorder=recorder,
        )
        await uc.execute(conversation_id=_CONV_ID, researched_company="Globex")
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.research
        assert recorder.events[0].conversation_id == _CONV_ID

    async def test_recorder_error_does_not_break_research(self) -> None:
        recorder = RaisingActionEventRecorder()
        repo = InMemoryResearchBriefRepository()
        uc = BuildBrief(
            FakeLLM(responses=[_brief_json()]),
            FakeWebResearch(search_results=[], pages={}),
            repo,
            recorder=recorder,
        )
        brief = await uc.execute(conversation_id=_CONV_ID, researched_company="Globex")
        assert brief is not None
        assert recorder.calls == 1


# ===========================================================================
# draft (GenerateDraft)
# ===========================================================================


class TestDraftRecording:
    async def test_records_one_draft_row(self) -> None:
        recorder = FakeActionEventRecorder()
        uc = GenerateDraft(
            llm=FakeLLM(responses=[_draft_json()]),
            drafts=InMemoryDraftRepository(),
            recorder=recorder,
        )
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text="5 years Python.",
            context=DraftContext(),
        )
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.draft
        assert recorder.events[0].conversation_id == _CONV_ID

    async def test_no_profile_does_not_record(self) -> None:
        # Drafting raises before the LLM/persist when no profile → no action recorded.
        recorder = FakeActionEventRecorder()
        uc = GenerateDraft(
            llm=FakeLLM(responses=[_draft_json()]),
            drafts=InMemoryDraftRepository(),
            recorder=recorder,
        )
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID, profile_text="  ", context=DraftContext()
            )
        assert recorder.events == []

    async def test_recorder_error_does_not_break_drafting(self) -> None:
        recorder = RaisingActionEventRecorder()
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(
            llm=FakeLLM(responses=[_draft_json()]), drafts=repo, recorder=recorder
        )
        draft = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text="5 years Python.",
            context=DraftContext(),
        )
        assert draft is not None
        assert recorder.calls == 1


# ===========================================================================
# filter (ClassifyRelevance) — incl. event-date passthrough + idempotency
# ===========================================================================


class TestFilterRecording:
    async def test_records_filter_with_event_date(self) -> None:
        # The caller passes the message's event date; the recorded filter row must carry
        # it verbatim (not now()) so a backdated import buckets correctly.
        event_date = datetime(2026, 1, 15, 8, 0, tzinfo=UTC)
        recorder = FakeActionEventRecorder()
        uc = ClassifyRelevance(
            llm=FakeLLM(responses=[_recruitment_json()]), recorder=recorder
        )
        await uc.execute(message_body="Hi, a role for you", occurred_at=event_date)
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.filter
        assert recorder.events[0].occurred_at == event_date
        # filter precedes any conversation (triage / pre-filter).
        assert recorder.events[0].conversation_id is None

    async def test_unavailable_classifier_does_not_record(self) -> None:
        # Two bad responses → the include-by-default fallback ("unavailable"): no real
        # classification ran, so no filter action is recorded.
        recorder = FakeActionEventRecorder()
        uc = ClassifyRelevance(
            llm=FakeLLM(responses=["not json", "still not json"]), recorder=recorder
        )
        result = await uc.execute(message_body="???")
        assert result.classified_by == "unavailable"
        assert recorder.events == []


# ===========================================================================
# message_added (IngestPaste) — event-date = the paste's source date
# ===========================================================================


class TestPasteRecording:
    async def test_records_message_added_on_source_date(self) -> None:
        paste_date = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)
        recorder = FakeActionEventRecorder()
        creator = FakeConversationCreator()
        uc = IngestPaste(creator=creator, recorder=recorder)
        await uc.execute(body="Hi Mikhail, a role.", message_date=paste_date)
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.message_added
        assert recorder.events[0].occurred_at == paste_date
        assert recorder.events[0].conversation_id == creator.fixed_id

    async def test_recorder_error_does_not_break_paste(self) -> None:
        recorder = RaisingActionEventRecorder()
        creator = FakeConversationCreator()
        uc = IngestPaste(creator=creator, recorder=recorder)
        result = await uc.execute(body="Hi Mikhail, a role.")
        assert result == creator.fixed_id
        assert recorder.calls == 1


# ===========================================================================
# ai_edit (ApplyAiEdit) — one row per applied patch, no message double-count
# ===========================================================================


class _AiEditFakes:
    def __init__(self, recorder) -> None:  # noqa: ANN001
        self.conversations = InMemoryConversationRepository()
        self.contacts = InMemoryContactRepository()
        self.messages = InMemoryMessageRepository()
        self.stage_events = InMemoryStageEventRepository()
        self.briefs = InMemoryResearchBriefRepository()
        # The inner AppendMessage is recorder-FREE on purpose, so a message op never also
        # records ``message_added`` — only the ai_edit row is emitted.
        self.uc = ApplyAiEdit(
            conversations=self.conversations,
            contacts=self.contacts,
            edit_brief=EditBrief(briefs=self.briefs),
            append_message=AppendMessage(
                conversations=self.conversations, messages=self.messages
            ),
            change_stage=ChangeStage(
                conversations=self.conversations, stage_events=self.stage_events
            ),
            recorder=recorder,
        )

    async def seed(self) -> Conversation:
        contact = await self.contacts.add(Contact(name="R", email="r@tp.com"))
        return await self.conversations.add(
            Conversation(
                contact_id=contact.id,  # type: ignore[arg-type]
                channel=Channel.email,
                direction=Direction.inbound,
                status=ConversationStatus.open,
                stage=ConversationStage.new,
            )
        )


class TestAiEditRecording:
    async def test_records_one_ai_edit_for_a_message_op(self) -> None:
        recorder = FakeActionEventRecorder()
        fakes = _AiEditFakes(recorder)
        conv = await fakes.seed()
        patch = [PatchOp(target=EditTarget.message, op=EditOp.append, after="A reply.")]
        await fakes.uc.execute(conversation_id=conv.id, patch=patch)  # type: ignore[arg-type]
        # Exactly one row, and it is ai_edit — NOT message_added (no double-count).
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.ai_edit
        assert recorder.events[0].conversation_id == conv.id

    async def test_one_row_per_patch_regardless_of_op_count(self) -> None:
        recorder = FakeActionEventRecorder()
        fakes = _AiEditFakes(recorder)
        conv = await fakes.seed()
        patch = [
            PatchOp(target=EditTarget.note, op=EditOp.set, after="A note."),
            PatchOp(
                target=EditTarget.field, op=EditOp.set, field="role_title", after="SRE"
            ),
        ]
        await fakes.uc.execute(conversation_id=conv.id, patch=patch)  # type: ignore[arg-type]
        assert len(recorder.events) == 1
        assert recorder.events[0].action_type is ActionEventType.ai_edit
