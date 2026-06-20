"""Unit tests for RegenerateDraftFlow (FR-07 regenerate, used by the FR-15 UI).

The flow is the coordination seam for "regenerate this draft in a different tone":
it reads the active profile, the stored extraction and the stored research brief,
assembles a :class:`DraftContext` from them, and delegates to the real
``GenerateDraft`` use-case (which demotes the prior current draft and adds the new
one). The orchestrator package MAY import across features — that is exactly what
this flow does.

These tests wire the REAL ``GenerateDraft`` against a scripted ``FakeLLM`` plus the
in-memory repositories/fakes, so they assert the end-to-end behaviour without any
network or database.

Scenarios:
1. Builds the DraftContext from the stored extraction + brief and calls the LLM
   with the requested tone; returns a persisted Draft with that tone.
2. The requested length_target is carried onto the draft.
3. Works when only an extraction exists (no brief) — empty position_requirements.
4. Works when neither extraction nor brief exists (thin context) as long as a profile exists.
5. No active profile → ValidationError propagates (GenerateDraft guards this).
"""

from uuid import uuid4

import pytest

from features.drafting.application.use_cases.generate_draft import GenerateDraft
from features.drafting.domain.models import Draft
from features.extraction.domain.models import Extraction
from features.profile.domain.models import Profile
from features.research.domain.models import Brief

# Production module — does NOT exist yet (RED phase).
from orchestrator.regenerate import RegenerateDraftFlow
from shared.db.enums import DraftTone, ProfileFormat
from shared.errors import ValidationError
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.drafting_fakes import InMemoryDraftRepository
from tests.fakes.extraction_fakes import InMemoryExtractionRepository
from tests.fakes.profile_fakes import InMemoryProfileRepository
from tests.fakes.research_fakes import InMemoryResearchBriefRepository
from tests.fakes.tracking_fakes import (
    InMemoryConversationRepository,
    InMemoryMessageRepository,
)

pytestmark = pytest.mark.asyncio

_CONV_ID = uuid4()

_VALID_PAYLOAD = '{"body": "Regenerated reply mentioning FastAPI.", "included_points": ["FastAPI"]}'


async def _seed_profile(profiles: InMemoryProfileRepository) -> None:
    await profiles.add(
        Profile(
            filename="cv.pdf",
            fmt=ProfileFormat.pdf,
            raw_text="5 years Python. Built REST APIs with FastAPI.",
            is_active=True,
        )
    )


async def _seed_extraction(
    extractions: InMemoryExtractionRepository,
    *,
    key_points: list[str] | None = None,
) -> None:
    await extractions.upsert(
        Extraction(
            conversation_id=_CONV_ID,
            hiring_company="Globex Corp",
            role_title="Staff Engineer",
            key_points=key_points or ["Backend-heavy role", "Remote-friendly"],
        )
    )


async def _seed_brief(
    briefs: InMemoryResearchBriefRepository,
    *,
    requirements: list[str] | None = None,
    relevance_notes: str | None = "Strong Python overlap.",
) -> None:
    await briefs.upsert(
        Brief(
            conversation_id=_CONV_ID,
            researched_company="Globex Corp",
            position_requirements=requirements or ["Python", "PostgreSQL"],
            relevance_notes=relevance_notes,
        )
    )


def _make_flow(
    *,
    profiles: InMemoryProfileRepository,
    extractions: InMemoryExtractionRepository,
    briefs: InMemoryResearchBriefRepository,
    llm: FakeLLM,
    drafts: InMemoryDraftRepository | None = None,
    conversations: InMemoryConversationRepository | None = None,
    messages: InMemoryMessageRepository | None = None,
) -> tuple[RegenerateDraftFlow, InMemoryDraftRepository]:
    repo = drafts or InMemoryDraftRepository()
    generate = GenerateDraft(llm=llm, drafts=repo)
    flow = RegenerateDraftFlow(
        profiles=profiles,
        extractions=extractions,
        briefs=briefs,
        conversations=conversations or InMemoryConversationRepository(),
        messages=messages or InMemoryMessageRepository(),
        generate_draft=generate,
    )
    return flow, repo


# ---------------------------------------------------------------------------
# 1-2. Happy path — context built from extraction + brief, tone honoured
# ---------------------------------------------------------------------------


class TestRegenerateHappyPath:
    async def test_returns_draft(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(
            conversation_id=_CONV_ID, tone=DraftTone.formal
        )
        assert isinstance(result, Draft)

    async def test_tone_carried_onto_draft(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(
            conversation_id=_CONV_ID, tone=DraftTone.formal
        )
        assert result.tone is DraftTone.formal

    async def test_body_from_llm(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.casual)
        assert "FastAPI" in result.body

    async def test_draft_persisted_as_current(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, repo = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)
        current = await repo.get_current(_CONV_ID)
        assert current is not None
        assert current.id == result.id

    async def test_prompt_includes_extraction_and_brief_context(self) -> None:
        """The DraftContext is assembled from the stored extraction + brief, so the
        prompt the LLM receives mentions the role title, key points and the
        position requirements."""
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions, key_points=["Backend-heavy role"])
        await _seed_brief(briefs, requirements=["Kubernetes"])
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)

        assert len(llm.calls) == 1
        prompt = llm.calls[0]
        assert "Staff Engineer" in prompt
        assert "Backend-heavy role" in prompt
        assert "Kubernetes" in prompt

    async def test_default_length_target_is_150(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)
        assert result.length_target == 150

    async def test_custom_length_target_carried_onto_draft(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(
            conversation_id=_CONV_ID, tone=DraftTone.formal, length_target=250
        )
        assert result.length_target == 250


# ---------------------------------------------------------------------------
# 3-4. Degraded context — missing brief / missing extraction
# ---------------------------------------------------------------------------


class TestRegenerateDegradedContext:
    async def test_works_without_brief(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()  # empty
        await _seed_profile(profiles)
        await _seed_extraction(extractions)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)
        assert isinstance(result, Draft)
        assert result.tone is DraftTone.formal

    async def test_works_without_extraction_or_brief(self) -> None:
        """A thin context (only the profile) still produces a draft."""
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()  # empty
        briefs = InMemoryResearchBriefRepository()  # empty
        await _seed_profile(profiles)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        result = await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.warm_professional)
        assert isinstance(result, Draft)


# ---------------------------------------------------------------------------
# 5. No active profile → ValidationError propagates
# ---------------------------------------------------------------------------


class TestRegenerateNoProfile:
    async def test_no_profile_raises_validation_error(self) -> None:
        profiles = InMemoryProfileRepository()  # no active profile
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        await _seed_extraction(extractions)
        await _seed_brief(briefs)
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        with pytest.raises(ValidationError):
            await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)

    async def test_no_profile_llm_not_called(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, _ = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        with pytest.raises(ValidationError):
            await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)
        assert len(llm.calls) == 0

    async def test_no_profile_nothing_persisted(self) -> None:
        profiles = InMemoryProfileRepository()
        extractions = InMemoryExtractionRepository()
        briefs = InMemoryResearchBriefRepository()
        llm = FakeLLM(responses=[_VALID_PAYLOAD])

        flow, repo = _make_flow(
            profiles=profiles, extractions=extractions, briefs=briefs, llm=llm
        )
        with pytest.raises(ValidationError):
            await flow.execute(conversation_id=_CONV_ID, tone=DraftTone.formal)
        assert repo.count() == 0
