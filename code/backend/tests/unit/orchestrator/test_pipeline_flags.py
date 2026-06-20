"""Unit tests for the FR-08 orchestrator integration — compute_flags inside the pipeline.

Production changes under test — do NOT exist yet (RED phase):
- PipelineOrchestrator.__init__ gains an OPTIONAL last param
  ``compute_flags: ComputeFlags | None = None``
- PipelineOrchestrator.run() calls compute_flags.execute() after research
  when extraction succeeds, populates PipelineResult.flags, and NEVER re-raises
  if compute_flags raises.
- PipelineResult gains a new field ``flags: list[Flag] = []``.

These tests construct PipelineOrchestrator WITH a stub ComputeFlags and verify:
1. When extraction succeeds, compute_flags.execute is called.
2. PipelineResult.flags is populated with the returned flags.
3. When compute_flags.execute raises, the pipeline records an error but still
   returns extraction/brief/draft (graceful degradation, NFR-04).

The existing test_pipeline.py constructs PipelineOrchestrator WITHOUT
compute_flags; the optional default must keep those tests passing (tested
implicitly by not modifying that file).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from features.drafting.domain.models import Draft, DraftContext
from features.extraction.domain.models import Extraction
from features.fit.domain.models import FitContext, Flag
from features.profile.domain.models import Goals, Profile
from features.research.domain.models import Brief
from features.tracking.domain.models import Message
from orchestrator.pipeline import PipelineOrchestrator, PipelineResult
from shared.db.enums import (
    Channel,
    Direction,
    FlagSeverity,
    FlagType,
    FlagVerdict,
    MessageSource,
    ProfileFormat,
)
from shared.errors import ProviderError

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()
MSG_ID = uuid4()


# ---------------------------------------------------------------------------
# Test doubles (minimal stubs, same style as test_pipeline.py)
# ---------------------------------------------------------------------------


class FakeMessageRepository:
    def __init__(self, message: Message | None) -> None:
        self._message = message

    async def latest_for_conversation(self, conversation_id: UUID) -> Message | None:
        return self._message

    async def list_by_conversation(self, conversation_id: UUID) -> list[Message]:
        return [self._message] if self._message is not None else []


class FakeProfileRepository:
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
    def __init__(self, goals: Goals | None) -> None:
        self._goals = goals

    async def get(self) -> Goals | None:
        return self._goals


class StubExtract:
    def __init__(self, *, result: Extraction | None = None, error: Exception | None = None) -> None:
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
        self.calls.append({"conversation_id": conversation_id})
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


class StubBuildBrief:
    def __init__(self, *, result: Brief) -> None:
        self._result = result

    async def execute(self, **kwargs: object) -> Brief:  # noqa: ANN003, ANN201
        return self._result


class StubGenerateDraft:
    def __init__(self, *, result: Draft | None = None) -> None:
        self._result = result

    async def execute(
        self,
        *,
        conversation_id: UUID,
        profile_text: str,
        context: DraftContext,
        tone: object = None,
        length_target: int = 150,
    ) -> Draft:
        assert self._result is not None
        return self._result


class StubComputeFlags:
    """Stub for ComputeFlags — returns a fixed flag list or raises."""

    def __init__(
        self,
        *,
        result: list[Flag] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._result = result if result is not None else []
        self._error = error
        self.calls: list[dict] = []

    async def execute(
        self,
        *,
        conversation_id: UUID,
        context: FitContext,
    ) -> list[Flag]:
        self.calls.append({"conversation_id": conversation_id, "context": context})
        if self._error is not None:
            raise self._error
        return self._result


# ---------------------------------------------------------------------------
# Domain object builders
# ---------------------------------------------------------------------------


def _message() -> Message:
    return Message(
        direction=Direction.inbound,
        channel=Channel.linkedin,
        body="Hi, we have a role at Globex.",
        source=MessageSource.paste,
        sent_at=datetime.now(UTC),
        conversation_id=CONV_ID,
        id=MSG_ID,
    )


def _extraction(*, role_title: str | None = "Cloud Architect") -> Extraction:
    return Extraction(
        conversation_id=CONV_ID,
        source_message_id=MSG_ID,
        hiring_company="Globex Corp",
        recruiter_company="Talent Agency",
        is_via_agency=False,
        role_title=role_title,
        key_points=["Remote", "Backend"],
        id=uuid4(),
    )


def _brief() -> Brief:
    return Brief(
        conversation_id=CONV_ID,
        researched_company="Globex Corp",
        position_requirements=["Python", "FastAPI"],
        relevance_notes="Strong Python match.",
        fit_flags=[],
        id=uuid4(),
    )


def _draft() -> Draft:
    return Draft(
        conversation_id=CONV_ID,
        body="Hi, thanks for reaching out.",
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


def _flag() -> Flag:
    return Flag(
        conversation_id=CONV_ID,
        type=FlagType.goal_fit,
        target="Cloud Architect",
        message="Role matches target.",
        severity=FlagSeverity.info,
        verdict=FlagVerdict.on_target,
        id=uuid4(),
        created_at=datetime.now(UTC),
    )


def _build_orchestrator(
    *,
    message: Message | None,
    extraction_result: Extraction | None = None,
    extraction_error: Exception | None = None,
    compute_flags: StubComputeFlags | None = None,
    profile: Profile | None = None,
) -> PipelineOrchestrator:
    return PipelineOrchestrator(
        messages=FakeMessageRepository(message),
        profiles=FakeProfileRepository(profile),
        goals=FakeGoalsRepository(None),
        extract=StubExtract(result=extraction_result, error=extraction_error),
        build_brief=StubBuildBrief(result=_brief()),
        generate_draft=StubGenerateDraft(result=_draft()),
        compute_flags=compute_flags,
    )


# ---------------------------------------------------------------------------
# compute_flags is called when extraction succeeds
# ---------------------------------------------------------------------------


class TestComputeFlagsCalledAfterExtraction:
    async def test_compute_flags_is_invoked_on_successful_extraction(self) -> None:
        stub = StubComputeFlags(result=[_flag()])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert len(stub.calls) == 1

    async def test_compute_flags_called_with_correct_conversation_id(self) -> None:
        stub = StubComputeFlags(result=[_flag()])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert stub.calls[0]["conversation_id"] == CONV_ID

    async def test_compute_flags_receives_fit_context(self) -> None:
        stub = StubComputeFlags(result=[_flag()])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert isinstance(stub.calls[0]["context"], FitContext)

    async def test_pipeline_result_flags_populated(self) -> None:
        flag = _flag()
        stub = StubComputeFlags(result=[flag])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert len(result.flags) == 1

    async def test_pipeline_result_flags_default_is_empty_list(self) -> None:
        """PipelineResult.flags must default to [] (backward-compat)."""
        r = PipelineResult(conversation_id=CONV_ID)
        assert r.flags == []


# ---------------------------------------------------------------------------
# compute_flags is NOT called when extraction fails
# ---------------------------------------------------------------------------


class TestComputeFlagsSkippedOnExtractionFailure:
    async def test_compute_flags_not_called_when_extraction_fails(self) -> None:
        stub = StubComputeFlags(result=[_flag()])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=None,
            extraction_error=ProviderError("LLM down"),
            compute_flags=stub,
            profile=_profile(),
        )
        await orch.run(conversation_id=CONV_ID)
        assert stub.calls == []

    async def test_flags_empty_when_extraction_fails(self) -> None:
        stub = StubComputeFlags(result=[_flag()])
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=None,
            extraction_error=ProviderError("LLM down"),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.flags == []


# ---------------------------------------------------------------------------
# Graceful degradation: compute_flags raises → pipeline still returns
# extraction/brief/draft, errors list gains entry, nothing re-raised
# ---------------------------------------------------------------------------


class TestComputeFlagsGracefulDegradation:
    async def test_pipeline_does_not_raise_when_compute_flags_raises(self) -> None:
        stub = StubComputeFlags(error=RuntimeError("flags exploded"))
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        # Must NOT raise.
        result = await orch.run(conversation_id=CONV_ID)
        assert isinstance(result, PipelineResult)

    async def test_extraction_still_present_when_compute_flags_raises(self) -> None:
        stub = StubComputeFlags(error=RuntimeError("flags exploded"))
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.extraction is not None

    async def test_draft_still_present_when_compute_flags_raises(self) -> None:
        stub = StubComputeFlags(error=RuntimeError("flags exploded"))
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.draft is not None

    async def test_error_recorded_when_compute_flags_raises(self) -> None:
        stub = StubComputeFlags(error=RuntimeError("flags exploded"))
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert any("flag" in e.lower() for e in result.errors)

    async def test_flags_empty_when_compute_flags_raises(self) -> None:
        stub = StubComputeFlags(error=RuntimeError("flags exploded"))
        orch = _build_orchestrator(
            message=_message(),
            extraction_result=_extraction(),
            compute_flags=stub,
            profile=_profile(),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.flags == []


# ---------------------------------------------------------------------------
# Backward-compatibility: constructing without compute_flags still works
# ---------------------------------------------------------------------------


class TestOrchestratorWithoutComputeFlags:
    async def test_no_compute_flags_arg_does_not_raise(self) -> None:
        """Existing callers that omit compute_flags must not break."""
        orch = PipelineOrchestrator(
            messages=FakeMessageRepository(_message()),
            profiles=FakeProfileRepository(_profile()),
            goals=FakeGoalsRepository(None),
            extract=StubExtract(result=_extraction()),
            build_brief=StubBuildBrief(result=_brief()),
            generate_draft=StubGenerateDraft(result=_draft()),
            # compute_flags intentionally omitted
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert isinstance(result, PipelineResult)

    async def test_flags_empty_when_no_compute_flags_arg(self) -> None:
        orch = PipelineOrchestrator(
            messages=FakeMessageRepository(_message()),
            profiles=FakeProfileRepository(_profile()),
            goals=FakeGoalsRepository(None),
            extract=StubExtract(result=_extraction()),
            build_brief=StubBuildBrief(result=_brief()),
            generate_draft=StubGenerateDraft(result=_draft()),
        )
        result = await orch.run(conversation_id=CONV_ID)
        assert result.flags == []
