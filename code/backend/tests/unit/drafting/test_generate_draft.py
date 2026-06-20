"""Unit tests for the GenerateDraft use-case (FR-07).

All tests use:
- ``FakeLLM`` (deterministic, no live model)
- ``InMemoryDraftRepository`` (implements ``DraftRepository`` without I/O)
- ``DraftContext`` (local DTO; no other feature imported)

Scenarios:
1. Happy path — valid payload → returns Draft with correct fields; persisted;
   demote_current called once before add.
2. No profile (empty / whitespace) → raises ValidationError; LLM NOT called;
   nothing stored.
3. Tone override (DraftTone.formal) and custom length_target → carried onto Draft.
4. Retry — first LLM response broken, second valid → succeeds on 2nd call.
5. Persistent failure — two bad responses → raises ValidationError; nothing stored.
6. Second successful generate demotes the first draft (only one is_current=True).
"""

import json
from uuid import uuid4

import pytest

# Production modules — do NOT exist yet (RED phase).
from features.drafting.application.use_cases.generate_draft import GenerateDraft
from features.drafting.domain.models import Draft, DraftContext
from shared.db.enums import DraftTone
from shared.errors import ValidationError
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.drafting_fakes import InMemoryDraftRepository

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# JSON fixture helpers
# ---------------------------------------------------------------------------

_CONV_ID = uuid4()

_PROFILE = "5 years Python. Built REST APIs with FastAPI and PostgreSQL."


def _valid_payload_json(**overrides: object) -> str:
    base: dict = {
        "body": "Hi, thanks for reaching out about the Staff Engineer role. "
                "I've built FastAPI services in production and would love to learn more.",
        "included_points": ["FastAPI production experience", "Python 5 yrs"],
    }
    base.update(overrides)
    return json.dumps(base)


# ---------------------------------------------------------------------------
# Helper factory
# ---------------------------------------------------------------------------


def _make_uc(
    llm_responses: list[str] | None = None,
) -> tuple[GenerateDraft, InMemoryDraftRepository, FakeLLM]:
    llm = FakeLLM(responses=llm_responses or [_valid_payload_json()])
    repo = InMemoryDraftRepository()
    uc = GenerateDraft(llm=llm, drafts=repo)
    return uc, repo, llm


# ---------------------------------------------------------------------------
# 1. Happy path
# ---------------------------------------------------------------------------


class TestGenerateDraftHappyPath:
    async def test_returns_draft_domain_object(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(hiring_company="Globex Corp", role_title="Staff Engineer"),
        )
        assert isinstance(result, Draft)

    async def test_returns_draft_with_correct_body(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert "FastAPI" in result.body

    async def test_returns_draft_with_included_points(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert "FastAPI production experience" in result.included_points

    async def test_is_current_true(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.is_current is True

    async def test_edited_by_user_false(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.edited_by_user is False

    async def test_draft_is_persisted(self) -> None:
        uc, repo, _ = _make_uc()
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert repo.count() == 1

    async def test_persisted_draft_retrievable_by_conversation(self) -> None:
        uc, repo, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        stored = await repo.get_current(_CONV_ID)
        assert stored is not None
        assert stored.id == result.id

    async def test_id_assigned_by_repository(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.id is not None

    async def test_conversation_id_set_on_result(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.conversation_id == _CONV_ID

    async def test_default_tone_is_warm_professional(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.tone == DraftTone.warm_professional

    async def test_default_length_target_is_150(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.length_target == 150

    async def test_demote_current_called_before_add(self) -> None:
        """The use-case must demote existing current before adding the new one.

        We verify this via the repository: after execute there is exactly
        one current draft (the new one) rather than two.
        """
        uc, repo, _ = _make_uc()
        # First execute — nothing to demote, one draft added.
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert repo.count_current(_CONV_ID) == 1


# ---------------------------------------------------------------------------
# 2. No profile — ValidationError; LLM not called; nothing stored
# ---------------------------------------------------------------------------


class TestGenerateDraftNoProfile:
    async def test_empty_string_raises_validation_error(self) -> None:
        uc, _, _ = _make_uc()
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text="",
                context=DraftContext(),
            )

    async def test_whitespace_only_raises_validation_error(self) -> None:
        uc, _, _ = _make_uc()
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text="   \t\n  ",
                context=DraftContext(),
            )

    async def test_llm_not_called_when_no_profile(self) -> None:
        uc, _, llm = _make_uc()
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text="",
                context=DraftContext(),
            )
        assert len(llm.calls) == 0

    async def test_nothing_stored_when_no_profile(self) -> None:
        uc, repo, _ = _make_uc()
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text="",
                context=DraftContext(),
            )
        assert repo.count() == 0

    async def test_error_message_mentions_profile(self) -> None:
        uc, _, _ = _make_uc()
        with pytest.raises(ValidationError, match="profile"):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text="",
                context=DraftContext(),
            )


# ---------------------------------------------------------------------------
# 3. Tone and length_target overrides
# ---------------------------------------------------------------------------


class TestGenerateDraftToneAndLength:
    async def test_formal_tone_carried_onto_draft(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
            tone=DraftTone.formal,
        )
        assert result.tone == DraftTone.formal

    async def test_casual_tone_carried_onto_draft(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
            tone=DraftTone.casual,
        )
        assert result.tone == DraftTone.casual

    async def test_custom_length_target_carried_onto_draft(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
            length_target=300,
        )
        assert result.length_target == 300

    async def test_tone_and_length_together(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
            tone=DraftTone.formal,
            length_target=200,
        )
        assert result.tone == DraftTone.formal
        assert result.length_target == 200


# ---------------------------------------------------------------------------
# 4. Retry — first response bad, second valid
# ---------------------------------------------------------------------------


class TestGenerateDraftRetry:
    async def test_retry_on_bad_first_response(self) -> None:
        """FakeLLM bad on first call, valid on second → use-case succeeds."""
        valid = _valid_payload_json(body="Retry succeeded.")
        uc, _, _ = _make_uc(llm_responses=["broken json here", valid])
        result = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert result.body == "Retry succeeded."

    async def test_exactly_two_llm_calls_on_retry(self) -> None:
        valid = _valid_payload_json()
        uc, _, llm = _make_uc(llm_responses=["nope", valid])
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert len(llm.calls) == 2

    async def test_draft_persisted_after_retry_success(self) -> None:
        valid = _valid_payload_json()
        uc, repo, _ = _make_uc(llm_responses=["bad", valid])
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert repo.count() == 1

    async def test_first_call_succeeds_uses_only_one_call(self) -> None:
        uc, _, llm = _make_uc(llm_responses=[_valid_payload_json()])
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        assert len(llm.calls) == 1


# ---------------------------------------------------------------------------
# 5. Persistent LLM failure — two bad responses
# ---------------------------------------------------------------------------


class TestGenerateDraftPersistentFailure:
    async def test_two_bad_responses_raises_validation_error(self) -> None:
        uc, _, _ = _make_uc(llm_responses=["broken", "also broken"])
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text=_PROFILE,
                context=DraftContext(),
            )

    async def test_nothing_stored_on_persistent_failure(self) -> None:
        uc, repo, _ = _make_uc(llm_responses=["broken", "also broken"])
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text=_PROFILE,
                context=DraftContext(),
            )
        assert repo.count() == 0

    async def test_exactly_two_llm_calls_on_double_failure(self) -> None:
        uc, _, llm = _make_uc(llm_responses=["bad", "bad"])
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text=_PROFILE,
                context=DraftContext(),
            )
        assert len(llm.calls) == 2

    async def test_no_current_draft_after_persistent_failure(self) -> None:
        uc, repo, _ = _make_uc(llm_responses=["bad", "bad"])
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                profile_text=_PROFILE,
                context=DraftContext(),
            )
        stored = await repo.get_current(_CONV_ID)
        assert stored is None


# ---------------------------------------------------------------------------
# 6. Second generate demotes the first (only one is_current at a time)
# ---------------------------------------------------------------------------


class TestGenerateDraftDemotion:
    async def test_second_generate_leaves_one_current(self) -> None:
        """After two successful generates for the same conversation there is
        exactly one is_current=True draft."""
        llm = FakeLLM(responses=[_valid_payload_json(), _valid_payload_json(body="Second draft.")])
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(llm=llm, drafts=repo)

        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )

        assert repo.count_current(_CONV_ID) == 1

    async def test_second_generate_current_is_the_newest(self) -> None:
        llm = FakeLLM(responses=[_valid_payload_json(), _valid_payload_json(body="Newest draft.")])
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(llm=llm, drafts=repo)

        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        second = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )

        current = await repo.get_current(_CONV_ID)
        assert current is not None
        assert current.id == second.id
        assert current.body == "Newest draft."

    async def test_first_draft_demoted_after_second_generate(self) -> None:
        llm = FakeLLM(responses=[_valid_payload_json(), _valid_payload_json(body="Second.")])
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(llm=llm, drafts=repo)

        first = await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )

        all_drafts = repo.all_for_conversation(_CONV_ID)
        first_stored = next(d for d in all_drafts if d.id == first.id)
        assert first_stored.is_current is False

    async def test_total_draft_count_after_two_generates(self) -> None:
        llm = FakeLLM(responses=[_valid_payload_json(), _valid_payload_json(body="B.")])
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(llm=llm, drafts=repo)

        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        await uc.execute(
            conversation_id=_CONV_ID,
            profile_text=_PROFILE,
            context=DraftContext(),
        )

        assert repo.count() == 2

    async def test_different_conversations_do_not_interfere(self) -> None:
        """Demoting current for conv A must not affect conv B's drafts."""
        conv_a = uuid4()
        conv_b = uuid4()
        llm = FakeLLM(
            responses=[
                _valid_payload_json(body="Conv A first."),
                _valid_payload_json(body="Conv B."),
                _valid_payload_json(body="Conv A second."),
            ]
        )
        repo = InMemoryDraftRepository()
        uc = GenerateDraft(llm=llm, drafts=repo)

        await uc.execute(
            conversation_id=conv_a,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        await uc.execute(
            conversation_id=conv_b,
            profile_text=_PROFILE,
            context=DraftContext(),
        )
        await uc.execute(
            conversation_id=conv_a,
            profile_text=_PROFILE,
            context=DraftContext(),
        )

        # Conv B should still have its one current draft untouched.
        assert repo.count_current(conv_b) == 1
        b_current = await repo.get_current(conv_b)
        assert b_current is not None
        assert b_current.body == "Conv B."
