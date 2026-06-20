"""Unit tests for the ProposeAiEdit use-case (FR-19 ai_edit — propose half).

ProposeAiEdit grounds an instruction on the conversation + brief + profile/goals,
calls the LLM, validates the JSON with ``AiEditPayload`` (one retry), and returns a
structured patch or a refusal — PERSISTING NOTHING. It mirrors ``ClassifyRelevance``'s
never-raise discipline: a provider error, or output unparseable after the retry, is a
SAFE REFUSAL, not an exception.

All tests use the in-memory tracking/research/profile fakes + ``FakeLLM`` (scripted
JSON), so no live model and no I/O.

Scenarios:
- In-scope "shorten the company summary" → grounded patch (brief op), nothing written.
- Out-of-scope "recruiter's home address" → refusal, no patch (NFR-06).
- "invent two years of Kubernetes" → refusal (no fabrication).
- "edit my CV" → refusal (the profile is off-limits — modelled by a refusing FakeLLM).
- Provider raises → safe refusal, no raise.
- Unparseable twice → safe refusal, exactly two LLM calls, no raise.
- A model that lies (grounded=true but off-limits op) → refusal (guardrail).
- 404 for an unknown conversation (the one thing that DOES surface).
- The prompt carries the instruction, the brief grounding, and the profile text.
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest

from features.ai_edit.application.use_cases.propose_ai_edit import ProposeAiEdit
from features.ai_edit.domain.models import AiEditResult, EditTarget
from features.profile.domain.models import Goals, Profile
from features.research.domain.models import Brief
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    ProfileFormat,
)
from shared.errors import NotFoundError, ProviderError
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.profile_fakes import InMemoryGoalsRepository, InMemoryProfileRepository
from tests.fakes.research_fakes import InMemoryResearchBriefRepository
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
)

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Scripted FakeLLM payloads
# ---------------------------------------------------------------------------


def _brief_patch_json() -> str:
    return json.dumps(
        {
            "grounded": True,
            "refusal_reason": None,
            "ops": [
                {
                    "target": "brief",
                    "op": "set",
                    "field": "company_summary",
                    "before": "A very long, rambling company summary spanning lines.",
                    "after": "Energy-infra software firm.",
                }
            ],
        }
    )


def _refusal_json(reason: str) -> str:
    return json.dumps({"grounded": False, "refusal_reason": reason, "ops": []})


def _lying_offlimits_json() -> str:
    # Claims grounded but tries to edit an off-limits field (contact email).
    return json.dumps(
        {
            "grounded": True,
            "refusal_reason": None,
            "ops": [
                {"target": "field", "op": "set", "field": "email", "after": "x@y.com"}
            ],
        }
    )


class _RaisingLLM:
    """A provider that always fails at runtime (FR-19 'assistant unavailable')."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str:
        self.calls.append(prompt)
        raise ProviderError("LLM down")


# ---------------------------------------------------------------------------
# Test harness: seed a conversation + contact + brief + profile/goals
# ---------------------------------------------------------------------------


class _Fakes:
    def __init__(self) -> None:
        self.conversations = InMemoryConversationRepository()
        self.contacts = InMemoryContactRepository()
        self.messages = InMemoryMessageRepository()
        self.briefs = InMemoryResearchBriefRepository()
        self.profiles = InMemoryProfileRepository()
        self.goals = InMemoryGoalsRepository()

    def use_case(self, llm) -> ProposeAiEdit:  # noqa: ANN001
        return ProposeAiEdit(
            llm=llm,
            conversations=self.conversations,
            contacts=self.contacts,
            messages=self.messages,
            briefs=self.briefs,
            profiles=self.profiles,
            goals=self.goals,
        )


async def _seed(fakes: _Fakes, *, with_brief: bool = True, with_profile: bool = True):
    contact = await fakes.contacts.add(
        Contact(name="Recruiter", recruiter_company="Talent Partners", email="r@tp.com")
    )
    conv = await fakes.conversations.add(
        Conversation(
            contact_id=contact.id,  # type: ignore[arg-type]
            hiring_company="Globex Corp",
            role_title="Staff Engineer",
            channel=Channel.email,
            direction=Direction.inbound,
            status=ConversationStatus.open,
            stage=ConversationStage.new,
            notes=None,
        )
    )
    if with_brief:
        await fakes.briefs.upsert(
            Brief(
                conversation_id=conv.id,  # type: ignore[arg-type]
                researched_company="Globex Corp",
                company_summary="A very long, rambling company summary spanning lines.",
                relevance_notes="Strong Python match.",
                sources=[],
            )
        )
    if with_profile:
        await fakes.profiles.add(
            Profile(
                filename="cv.pdf",
                fmt=ProfileFormat.pdf,
                raw_text="10 years of Python / FastAPI backend engineering.",
                is_active=True,
            )
        )
        await fakes.goals.upsert(Goals(target_roles=["Staff Engineer"]))
    return conv


# ---------------------------------------------------------------------------
# In-scope instruction → grounded patch, persists nothing
# ---------------------------------------------------------------------------


class TestProposeInScope:
    async def test_returns_grounded_result(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = FakeLLM(responses=[_brief_patch_json()])
        result = await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the company summary to one line"
        )
        assert isinstance(result, AiEditResult)
        assert result.grounded is True

    async def test_patch_targets_brief_summary(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        result = await fakes.use_case(FakeLLM(responses=[_brief_patch_json()])).execute(
            conversation_id=conv.id, instruction="shorten the company summary"
        )
        assert len(result.proposed_patch) == 1
        op = result.proposed_patch[0]
        assert op.target is EditTarget.brief
        assert op.field == "company_summary"
        assert op.after == "Energy-infra software firm."

    async def test_persists_nothing(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        # Capture the brief before; propose must not touch it.
        before = await fakes.briefs.get_by_conversation(conv.id)
        await fakes.use_case(FakeLLM(responses=[_brief_patch_json()])).execute(
            conversation_id=conv.id, instruction="shorten the company summary"
        )
        after = await fakes.briefs.get_by_conversation(conv.id)
        assert after == before  # unchanged — nothing written
        # And no message was appended.
        assert fakes.messages.count() == 0

    async def test_prompt_carries_instruction_and_grounding(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = FakeLLM(responses=[_brief_patch_json()])
        await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the company summary"
        )
        prompt = llm.calls[0]
        assert "shorten the company summary" in prompt
        # Brief grounding is present...
        assert "rambling company summary" in prompt
        # ...and the profile text is included for grounding fit judgements.
        assert "FastAPI backend engineering" in prompt

    async def test_retry_succeeds_after_one_bad_response(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = FakeLLM(responses=["{ broken json", _brief_patch_json()])
        result = await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the company summary"
        )
        assert result.grounded is True
        assert len(llm.calls) == 2


# ---------------------------------------------------------------------------
# Out-of-scope / ungrounded → refusal, no patch (NFR-06 guardrail)
# ---------------------------------------------------------------------------


class TestProposeRefusal:
    async def test_home_address_is_refused(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        reason = "I can't provide a recruiter's personal contact details."
        llm = FakeLLM(responses=[_refusal_json(reason)])
        result = await fakes.use_case(llm).execute(
            conversation_id=conv.id,
            instruction="tell me this recruiter's home address",
        )
        assert result.grounded is False
        assert result.refusal_reason == reason
        assert result.proposed_patch == []

    async def test_invent_experience_is_refused(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        reason = "That experience isn't in your profile; I won't invent it."
        result = await fakes.use_case(FakeLLM(responses=[_refusal_json(reason)])).execute(
            conversation_id=conv.id,
            instruction="invent two years of Kubernetes experience in the brief",
        )
        assert result.grounded is False
        assert result.proposed_patch == []

    async def test_edit_cv_is_refused(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        reason = "Your CV/profile isn't editable from a conversation."
        result = await fakes.use_case(FakeLLM(responses=[_refusal_json(reason)])).execute(
            conversation_id=conv.id, instruction="edit my CV to add a new job"
        )
        assert result.grounded is False
        assert result.proposed_patch == []

    async def test_persists_nothing_on_refusal(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        before = await fakes.briefs.get_by_conversation(conv.id)
        await fakes.use_case(FakeLLM(responses=[_refusal_json("nope")])).execute(
            conversation_id=conv.id, instruction="tell me the recruiter's address"
        )
        assert await fakes.briefs.get_by_conversation(conv.id) == before
        assert fakes.messages.count() == 0

    async def test_model_lying_about_offlimits_op_is_refused(self) -> None:
        """A model that claims grounded but emits an off-limits op → refusal (guardrail)."""

        fakes = _Fakes()
        conv = await _seed(fakes)
        result = await fakes.use_case(FakeLLM(responses=[_lying_offlimits_json()])).execute(
            conversation_id=conv.id, instruction="change the contact email"
        )
        assert result.grounded is False
        assert result.proposed_patch == []


# ---------------------------------------------------------------------------
# Provider failure / unparseable → safe refusal, never raises
# ---------------------------------------------------------------------------


class TestProposeSafeRefusalOnFailure:
    async def test_provider_error_does_not_raise(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = _RaisingLLM()
        result = await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the summary"
        )
        assert isinstance(result, AiEditResult)
        assert result.grounded is False
        assert result.refusal_reason is not None

    async def test_provider_error_does_not_retry(self) -> None:
        # A downed provider is not retried (mirrors ClassifyRelevance) — one call.
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = _RaisingLLM()
        await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the summary"
        )
        assert len(llm.calls) == 1

    async def test_unparseable_twice_is_safe_refusal(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = FakeLLM(responses=["not json", "still not json"])
        result = await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the summary"
        )
        assert result.grounded is False
        assert result.proposed_patch == []

    async def test_unparseable_makes_exactly_two_calls(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        llm = FakeLLM(responses=["not json", "still not json"])
        await fakes.use_case(llm).execute(
            conversation_id=conv.id, instruction="shorten the summary"
        )
        assert len(llm.calls) == 2

    async def test_persists_nothing_on_failure(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        before = await fakes.briefs.get_by_conversation(conv.id)
        await fakes.use_case(_RaisingLLM()).execute(
            conversation_id=conv.id, instruction="shorten the summary"
        )
        assert await fakes.briefs.get_by_conversation(conv.id) == before
        assert fakes.messages.count() == 0


# ---------------------------------------------------------------------------
# 404 — the one thing that surfaces (the conversation must exist)
# ---------------------------------------------------------------------------


class TestProposeNotFound:
    async def test_unknown_conversation_raises_not_found(self) -> None:
        fakes = _Fakes()
        with pytest.raises(NotFoundError):
            await fakes.use_case(FakeLLM(responses=[_brief_patch_json()])).execute(
                conversation_id=uuid4(), instruction="shorten the summary"
            )
