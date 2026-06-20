"""Unit tests for the synchronous pipeline orchestrator (Inc 10 / ADR-006).

The orchestrator wires the per-message pipeline — extract → research → draft —
behind one call, degrading gracefully so a failed stage never loses the already
persisted conversation + message (NFR-04). These tests drive it against small
stub use-cases (recording call order + arguments) plus the in-memory tracking /
profile fakes, so they touch neither the network nor a live model.

Production module under test — does NOT exist yet (RED phase):
    ``orchestrator.pipeline`` → ``PipelineOrchestrator`` + ``PipelineResult``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from features.drafting.domain.models import Draft, DraftContext
from features.extraction.domain.models import Extraction
from features.profile.domain.models import Goals, Profile
from features.research.domain.models import Brief
from features.tracking.domain.models import Message
from orchestrator.pipeline import PipelineOrchestrator, PipelineResult
from shared.db.enums import (
    Channel,
    ConversationStage,
    Direction,
    MessageSource,
    ProfileFormat,
)
from shared.errors import ProviderError

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()
MSG_ID = uuid4()


# ---------------------------------------------------------------------------
# Test doubles — record call order + the arguments each stage received.
# ---------------------------------------------------------------------------


class FakeMessageRepository:
    """Minimal ``MessageRepository`` stub: the latest + the (one-message) thread."""

    def __init__(self, message: Message | None) -> None:
        self._message = message

    async def latest_for_conversation(self, conversation_id: UUID) -> Message | None:
        return self._message

    async def list_by_conversation(self, conversation_id: UUID) -> list[Message]:
        return [self._message] if self._message is not None else []


class FakeProfileRepository:
    """Minimal ``ProfileRepository`` stub returning fixed grounding text (RW-3).

    Built from an optional fixed profile so the existing test scenarios (profile
    present vs absent) keep reading naturally; ``get_grounding_text`` renders the
    document with the same header the real adapter uses, or ``""`` when absent.
    """

    def __init__(self, profile: Profile | None) -> None:
        self._profile = profile

    async def get_grounding_text(self) -> str:
        if self._profile is None:
            return ""
        return (
            f"# {self._profile.doc_type.value}: {self._profile.filename}\n"
            f"{self._profile.raw_text}"
        )


class FakeGoalsRepository:
    """Minimal ``GoalsRepository`` stub returning fixed goals."""

    def __init__(self, goals: Goals | None) -> None:
        self._goals = goals

    async def get(self) -> Goals | None:
        return self._goals


class StubExtract:
    """Stub for ``ExtractOpportunity`` — returns a fixed extraction or raises."""

    def __init__(
        self,
        log: list[str],
        *,
        result: Extraction | None = None,
        error: Exception | None = None,
    ) -> None:
        self._log = log
        self._result = result
        self._error = error
        self.calls: list[dict] = []

    async def execute(
        self,
        *,
        conversation_id: UUID,
        source_message_id: UUID | None,
        message_body: str,
        force: bool = False,
    ) -> Extraction:
        self._log.append("extract")
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "source_message_id": source_message_id,
                "message_body": message_body,
            }
        )
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


class StubBuildBrief:
    """Stub for ``BuildBrief`` — returns a fixed brief; records its arguments."""

    def __init__(self, log: list[str], *, result: Brief) -> None:
        self._log = log
        self._result = result
        self.calls: list[dict] = []

    async def execute(
        self,
        *,
        conversation_id: UUID,
        researched_company: str,
        job_url: str | None = None,
        profile_text: str | None = None,
        goals_summary: str | None = None,
    ) -> Brief:
        self._log.append("research")
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "researched_company": researched_company,
                "job_url": job_url,
                "profile_text": profile_text,
                "goals_summary": goals_summary,
            }
        )
        return self._result


class StubGenerateDraft:
    """Stub for ``GenerateDraft`` — returns a fixed draft; records its context."""

    def __init__(
        self,
        log: list[str],
        *,
        result: Draft | None = None,
        error: Exception | None = None,
    ) -> None:
        self._log = log
        self._result = result
        self._error = error
        self.calls: list[dict] = []

    async def execute(
        self,
        *,
        conversation_id: UUID,
        profile_text: str,
        context: DraftContext,
        tone=None,  # noqa: ANN001 — orchestrator passes the use-case default
        length_target: int = 150,
    ) -> Draft:
        self._log.append("draft")
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "profile_text": profile_text,
                "context": context,
            }
        )
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


# ---------------------------------------------------------------------------
# Builders for fixed domain objects.
# ---------------------------------------------------------------------------


def _message(body: str = "Hi, we have a role at Globex.") -> Message:
    return Message(
        direction=Direction.inbound,
        channel=Channel.linkedin,
        body=body,
        source=MessageSource.paste,
        sent_at=datetime.now(UTC),
        conversation_id=CONV_ID,
        id=MSG_ID,
    )


def _extraction(
    *,
    hiring_company: str | None = "Globex Corp",
    recruiter_company: str | None = "Talent Agency",
    is_via_agency: bool = False,
    role_title: str | None = "Staff Engineer",
    job_url: str | None = "https://jobs.globex.com/1",
) -> Extraction:
    return Extraction(
        conversation_id=CONV_ID,
        source_message_id=MSG_ID,
        hiring_company=hiring_company,
        recruiter_company=recruiter_company,
        is_via_agency=is_via_agency,
        role_title=role_title,
        key_points=["Remote", "Backend"],
        job_url=job_url,
        id=uuid4(),
    )


def _brief(*, fit_flags: list[str] | None = None) -> Brief:
    return Brief(
        conversation_id=CONV_ID,
        researched_company="Globex Corp",
        position_requirements=["Python", "FastAPI"],
        relevance_notes="Strong Python match.",
        fit_flags=fit_flags or [],
        id=uuid4(),
    )


def _draft() -> Draft:
    return Draft(
        conversation_id=CONV_ID,
        body="Hi, thanks for reaching out about the Staff Engineer role...",
        included_points=["Python"],
        id=uuid4(),
    )


def _profile() -> Profile:
    return Profile(
        filename="cv.pdf",
        fmt=ProfileFormat.pdf,
        raw_text="10 years of Python backend experience.",
        is_active=True,
        id=uuid4(),
    )


class StubClassifyStage:
    """Fake ClassifyStage (FR-10): returns a fixed stage or raises; records its calls."""

    def __init__(
        self, *, result: ConversationStage | None = None, raises: bool = False
    ) -> None:
        self._result = result
        self._raises = raises
        self.calls: list[UUID] = []

    async def execute(self, *, conversation_id: UUID) -> ConversationStage | None:
        self.calls.append(conversation_id)
        if self._raises:
            raise RuntimeError("classify boom")
        return self._result


def _build(
    *,
    message: Message | None,
    extract: StubExtract,
    build_brief: StubBuildBrief,
    generate_draft: StubGenerateDraft,
    profile: Profile | None,
    goals: Goals | None = None,
    classify_stage: StubClassifyStage | None = None,
) -> PipelineOrchestrator:
    return PipelineOrchestrator(
        messages=FakeMessageRepository(message),
        profiles=FakeProfileRepository(profile),
        goals=FakeGoalsRepository(goals),
        extract=extract,
        build_brief=build_brief,
        generate_draft=generate_draft,
        classify_stage=classify_stage,
    )


# ---------------------------------------------------------------------------
# Happy path — all three stages run, in order, no errors.
# ---------------------------------------------------------------------------


class TestHappyPath:
    async def test_returns_pipeline_result(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert isinstance(result, PipelineResult)

    async def test_all_three_set(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.extraction is not None
        assert result.brief is not None
        assert result.draft is not None

    async def test_no_errors(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.errors == []

    async def test_conversation_id_propagated(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.conversation_id == CONV_ID

    async def test_call_order_extract_research_draft(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert log == ["extract", "research", "draft"]

    async def test_extract_receives_message_body_and_id(self) -> None:
        log: list[str] = []
        extract = StubExtract(log, result=_extraction())
        orch = _build(
            message=_message(body="Specific body text."),
            extract=extract,
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert extract.calls[0]["message_body"] == "Specific body text."
        assert extract.calls[0]["source_message_id"] == MSG_ID

    async def test_draft_context_carries_brief_requirements(self) -> None:
        log: list[str] = []
        generate = StubGenerateDraft(log, result=_draft())
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=generate,
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        ctx: DraftContext = generate.calls[0]["context"]
        assert ctx.position_requirements == ["Python", "FastAPI"]
        assert ctx.relevance_notes == "Strong Python match."
        assert ctx.role_title == "Staff Engineer"


# ---------------------------------------------------------------------------
# No message to process.
# ---------------------------------------------------------------------------


class TestNoMessage:
    async def test_records_no_message_error(self) -> None:
        log: list[str] = []
        orch = _build(
            message=None,
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert any("no message to process" in e for e in result.errors)

    async def test_nothing_produced(self) -> None:
        log: list[str] = []
        orch = _build(
            message=None,
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.extraction is None
        assert result.brief is None
        assert result.draft is None
        assert log == []


# ---------------------------------------------------------------------------
# Agency rule — research targets the CLIENT, not the agency.
# ---------------------------------------------------------------------------


class TestAgencyRule:
    async def test_research_uses_client_company(self) -> None:
        log: list[str] = []
        build_brief = StubBuildBrief(log, result=_brief())
        orch = _build(
            message=_message(),
            extract=StubExtract(
                log,
                result=_extraction(
                    is_via_agency=True,
                    hiring_company="ClientCo",
                    recruiter_company="RecruiterAgency",
                ),
            ),
            build_brief=build_brief,
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert build_brief.calls[0]["researched_company"] == "ClientCo"

    async def test_falls_back_to_recruiter_company_when_no_client(self) -> None:
        log: list[str] = []
        build_brief = StubBuildBrief(log, result=_brief())
        orch = _build(
            message=_message(),
            extract=StubExtract(
                log,
                result=_extraction(
                    hiring_company=None,
                    recruiter_company="RecruiterAgency",
                ),
            ),
            build_brief=build_brief,
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert build_brief.calls[0]["researched_company"] == "RecruiterAgency"


# ---------------------------------------------------------------------------
# Stage classification step (FR-10) — optional, advisory, degrades gracefully.
# ---------------------------------------------------------------------------


class TestClassifyStageStep:
    async def test_classified_stage_reaches_the_result(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
            classify_stage=StubClassifyStage(result=ConversationStage.interview),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.stage is ConversationStage.interview

    async def test_classify_failure_is_swallowed_and_recorded(self) -> None:
        # Stage classification is advisory: a failure must NOT abort the run — the
        # extraction + draft already persisted survive (NFR-04), and the error is noted.
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
            classify_stage=StubClassifyStage(raises=True),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.stage is None
        assert any("stage classification failed" in e for e in result.errors)
        assert result.extraction is not None
        assert result.draft is not None

    async def test_no_classify_stage_skips_cleanly(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
            classify_stage=None,
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.stage is None
        assert not any("stage classification" in e for e in result.errors)


# ---------------------------------------------------------------------------
# Extraction failure (provider down) — degrade, no data loss, no draft.
# ---------------------------------------------------------------------------


class TestExtractionFailure:
    async def test_run_does_not_raise(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, error=ProviderError("LLM down")),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        # Must NOT raise — the conversation + message are already persisted.
        result = await orch.run(conversation_id=CONV_ID)
        assert isinstance(result, PipelineResult)

    async def test_extraction_is_none(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, error=ProviderError("LLM down")),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.extraction is None

    async def test_error_recorded(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, error=ProviderError("LLM down")),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert any("extraction failed" in e for e in result.errors)

    async def test_draft_and_brief_skipped(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, error=ProviderError("LLM down")),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.brief is None
        assert result.draft is None
        # Neither downstream stage was even invoked.
        assert log == ["extract"]


# ---------------------------------------------------------------------------
# Research degraded but draft STILL happens (NFR-04 #1).
# ---------------------------------------------------------------------------


class TestResearchDegradedDraftStillHappens:
    async def test_draft_generated_despite_limited_research(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief(fit_flags=["limited research"])),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.draft is not None
        assert "limited research" in result.brief.fit_flags  # type: ignore[union-attr]

    async def test_draft_still_happens_when_brief_raises(self) -> None:
        """BuildBrief never raises in production, but the orchestrator wraps it
        defensively — a thrown brief must not abort drafting."""
        log: list[str] = []

        class RaisingBuildBrief(StubBuildBrief):
            async def execute(self, **kwargs):  # noqa: ANN003, ANN201
                self._log.append("research")
                raise ProviderError("unexpected research crash")

        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=RaisingBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.brief is None
        assert result.draft is not None  # drafting proceeds with an absent brief
        assert log == ["extract", "research", "draft"]


# ---------------------------------------------------------------------------
# No active profile — draft skipped, extraction + brief still produced.
# ---------------------------------------------------------------------------


class TestNoActiveProfile:
    async def test_draft_skipped_with_error(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=None,
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.draft is None
        assert any("no active profile" in e.lower() for e in result.errors)

    async def test_extraction_and_brief_still_produced(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=None,
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.extraction is not None
        assert result.brief is not None

    async def test_generate_draft_not_invoked(self) -> None:
        log: list[str] = []
        generate = StubGenerateDraft(log, result=_draft())
        orch = _build(
            message=_message(),
            extract=StubExtract(log, result=_extraction()),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=generate,
            profile=None,
        )
        await orch.run(conversation_id=CONV_ID)
        assert generate.calls == []
        assert "draft" not in log


# ---------------------------------------------------------------------------
# No company to research — extraction had no company at all.
# ---------------------------------------------------------------------------


class TestNoCompanyToResearch:
    async def test_research_skipped_with_error(self) -> None:
        log: list[str] = []
        build_brief = StubBuildBrief(log, result=_brief())
        orch = _build(
            message=_message(),
            extract=StubExtract(
                log,
                result=_extraction(hiring_company=None, recruiter_company=None),
            ),
            build_brief=build_brief,
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.brief is None
        assert build_brief.calls == []
        assert any("no company to research" in e for e in result.errors)

    async def test_draft_still_happens_without_company(self) -> None:
        log: list[str] = []
        orch = _build(
            message=_message(),
            extract=StubExtract(
                log,
                result=_extraction(hiring_company=None, recruiter_company=None),
            ),
            build_brief=StubBuildBrief(log, result=_brief()),
            generate_draft=StubGenerateDraft(log, result=_draft()),
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        # No company → no brief, but extraction + profile are present, so a draft
        # is still produced (grounded on the thin context).
        assert result.draft is not None
