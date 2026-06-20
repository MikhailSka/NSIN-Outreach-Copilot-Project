"""Unit tests for the ExtractOpportunity use-case (FR-05).

All tests use ``FakeLLM`` (scripted responses, no live model) and the
``InMemoryExtractionRepository`` in-memory fake.

Scenarios:
- Valid JSON on first call → returns Extraction with parsed fields; persisted.
- Absent optional fields stay None / [] (NOT fabricated).
- Agency case: is_via_agency=True + hiring_company + recruiter_company round-trip.
- Retry: first response is broken JSON, second is valid → succeeds (2 generate calls).
- Persistent failure: both responses invalid → raises ValidationError; nothing persisted.
- Edited guard (force=False): existing extraction with edited_by_user=True is returned
  unchanged and the LLM is NOT called.
- Edited guard (force=True): even with edited_by_user=True, the LLM is re-invoked.
"""

import json
from dataclasses import replace
from uuid import uuid4

import pytest

# Production modules (will not exist until the implementer writes them — RED).
from features.extraction.application.use_cases.extract_opportunity import (
    ExtractOpportunity,
)
from features.extraction.domain.models import Extraction
from shared.db.enums import EmploymentType, OutreachIntent, RemoteMode, Seniority
from shared.errors import ValidationError
from shared.llm.adapters.fake import FakeLLM
from tests.fakes.extraction_fakes import InMemoryExtractionRepository

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# JSON fixtures
# ---------------------------------------------------------------------------

_CONV_ID = uuid4()
_MSG_ID = uuid4()


def _valid_json(**overrides: object) -> str:
    base: dict = {
        "hiring_company": "Globex Corp",
        "recruiter_company": None,
        "is_via_agency": False,
        "role_title": "Staff Engineer",
        "recruiter_name": "Bob Jones",
        "seniority": "senior",
        "employment_type": "perm",
        "location": "Warsaw, PL",
        "remote": "hybrid",
        "compensation": "30 000 PLN/month",
        "tech_stack": ["Python", "Kubernetes"],
        "key_points": ["Startup", "Equity"],
        "job_url": "https://jobs.globex.com/1",
        "intent": "new_role",
        "summary": "Staff Engineer at Globex Corp, Warsaw/hybrid.",
        "confidence": {"role_title": 0.9},
    }
    base.update(overrides)
    return json.dumps(base)


def _agency_json() -> str:
    return _valid_json(
        is_via_agency=True,
        hiring_company="ClientCo",
        recruiter_company="AgencyX",
        summary="ClientCo role via AgencyX.",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_uc(
    responses: list[str] | None = None,
) -> tuple[ExtractOpportunity, InMemoryExtractionRepository, FakeLLM]:
    llm = FakeLLM(responses=responses or [_valid_json()])
    repo = InMemoryExtractionRepository()
    uc = ExtractOpportunity(llm=llm, extractions=repo)
    return uc, repo, llm


# ---------------------------------------------------------------------------
# Happy path — valid JSON on first call
# ---------------------------------------------------------------------------


class TestExtractOpportunityHappyPath:
    async def test_returns_extraction_domain_object(self) -> None:
        uc, repo, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert isinstance(result, Extraction)

    async def test_conversation_id_set_on_result(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.conversation_id == _CONV_ID

    async def test_source_message_id_set_on_result(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.source_message_id == _MSG_ID

    async def test_role_title_parsed_from_llm_response(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.role_title == "Staff Engineer"

    async def test_summary_parsed_from_llm_response(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.summary == "Staff Engineer at Globex Corp, Warsaw/hybrid."

    async def test_seniority_parsed_as_enum(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.seniority is Seniority.senior

    async def test_employment_type_parsed_as_enum(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.employment_type is EmploymentType.perm

    async def test_remote_parsed_as_enum(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.remote is RemoteMode.hybrid

    async def test_intent_parsed_as_enum(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.intent is OutreachIntent.new_role

    async def test_tech_stack_parsed_as_list(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.tech_stack == ["Python", "Kubernetes"]

    async def test_result_is_persisted_to_repo(self) -> None:
        uc, repo, _ = _make_uc()
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert repo.count() == 1

    async def test_persisted_extraction_retrievable_by_conversation(self) -> None:
        uc, repo, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        stored = await repo.get_by_conversation(_CONV_ID)
        assert stored is not None
        assert stored.id == result.id

    async def test_edited_by_user_is_false_on_fresh_extraction(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.edited_by_user is False

    async def test_exactly_one_llm_call_on_success(self) -> None:
        uc, _, llm = _make_uc()
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Hi Mikhail, we have a role.",
        )
        assert len(llm.calls) == 1

    async def test_source_message_id_none_is_accepted(self) -> None:
        uc, _, _ = _make_uc()
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="Hi Mikhail, we have a role.",
        )
        assert result.source_message_id is None


# ---------------------------------------------------------------------------
# Null optionals are NOT fabricated
# ---------------------------------------------------------------------------


class TestExtractOpportunityNullsNotFabricated:
    async def test_null_compensation_stays_none(self) -> None:
        llm = FakeLLM(responses=[_valid_json(compensation=None)])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.compensation is None

    async def test_null_hiring_company_stays_none(self) -> None:
        llm = FakeLLM(responses=[_valid_json(hiring_company=None)])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.hiring_company is None

    async def test_absent_tech_stack_stays_empty_list(self) -> None:
        data = json.loads(_valid_json())
        del data["tech_stack"]
        llm = FakeLLM(responses=[json.dumps(data)])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.tech_stack == []

    async def test_null_seniority_stays_none(self) -> None:
        llm = FakeLLM(responses=[_valid_json(seniority=None)])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.seniority is None


# ---------------------------------------------------------------------------
# Agency case
# ---------------------------------------------------------------------------


class TestExtractOpportunityAgency:
    async def test_is_via_agency_true(self) -> None:
        llm = FakeLLM(responses=[_agency_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.is_via_agency is True

    async def test_hiring_company_is_client_not_agency(self) -> None:
        llm = FakeLLM(responses=[_agency_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.hiring_company == "ClientCo"

    async def test_recruiter_company_is_agency(self) -> None:
        llm = FakeLLM(responses=[_agency_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.recruiter_company == "AgencyX"


# ---------------------------------------------------------------------------
# Retry — broken JSON then valid JSON
# ---------------------------------------------------------------------------


class TestExtractOpportunityRetry:
    async def test_retry_succeeds_on_second_call(self) -> None:
        llm = FakeLLM(responses=["{ broken json", _valid_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
        )
        assert isinstance(result, Extraction)

    async def test_retry_makes_exactly_two_llm_calls(self) -> None:
        llm = FakeLLM(responses=["{ broken json", _valid_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
        )
        assert len(llm.calls) == 2

    async def test_retry_result_is_persisted(self) -> None:
        llm = FakeLLM(responses=["{ broken json", _valid_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
        )
        assert repo.count() == 1

    async def test_retry_role_title_comes_from_second_response(self) -> None:
        second = _valid_json(role_title="Retry Title")
        llm = FakeLLM(responses=["bad", second])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
        )
        assert result.role_title == "Retry Title"


# ---------------------------------------------------------------------------
# Persistent failure — both responses invalid
# ---------------------------------------------------------------------------


class TestExtractOpportunityPersistentFailure:
    async def test_raises_validation_error_on_two_bad_responses(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                source_message_id=None,
                message_body="msg",
            )

    async def test_nothing_persisted_on_failure(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                source_message_id=None,
                message_body="msg",
            )
        assert repo.count() == 0

    async def test_exactly_two_llm_calls_on_failure(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        with pytest.raises(ValidationError):
            await uc.execute(
                conversation_id=_CONV_ID,
                source_message_id=None,
                message_body="msg",
            )
        assert len(llm.calls) == 2


# ---------------------------------------------------------------------------
# Edited guard
# ---------------------------------------------------------------------------


async def _seed_edited_extraction(repo: InMemoryExtractionRepository) -> Extraction:
    """Persist an extraction that has been edited by the user."""
    extraction = Extraction(
        conversation_id=_CONV_ID,
        source_message_id=None,
        role_title="User-Edited Title",
        summary="User edited this.",
        edited_by_user=True,
    )
    return await repo.upsert(extraction)


class TestExtractOpportunityEditedGuard:
    async def test_edited_force_false_returns_existing_unchanged(self) -> None:
        repo = InMemoryExtractionRepository()
        existing = await _seed_edited_extraction(repo)
        llm = FakeLLM(responses=[_valid_json()])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
            force=False,
        )
        # The returned extraction must be the existing one (same id).
        assert result.id == existing.id

    async def test_edited_force_false_llm_not_called(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed_edited_extraction(repo)
        llm = FakeLLM(responses=[_valid_json()])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
            force=False,
        )
        assert len(llm.calls) == 0

    async def test_edited_force_false_user_edits_preserved(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed_edited_extraction(repo)
        llm = FakeLLM(responses=[_valid_json()])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
            force=False,
        )
        assert result.role_title == "User-Edited Title"
        assert result.edited_by_user is True

    async def test_edited_force_true_calls_llm(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed_edited_extraction(repo)
        llm = FakeLLM(responses=[_valid_json()])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
            force=True,
        )
        assert len(llm.calls) == 1

    async def test_edited_force_true_overwrites_with_new_extraction(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed_edited_extraction(repo)
        llm = FakeLLM(responses=[_valid_json(role_title="Fresh From LLM")])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        result = await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=None,
            message_body="msg",
            force=True,
        )
        assert result.role_title == "Fresh From LLM"

    async def test_non_edited_extraction_always_re_extracts(self) -> None:
        """force=False but edited_by_user=False → LLM is still called."""
        conv_id = uuid4()
        repo = InMemoryExtractionRepository()
        # Seed an extraction that has NOT been edited.
        existing = Extraction(
            conversation_id=conv_id,
            source_message_id=None,
            summary="Old summary.",
            edited_by_user=False,
        )
        await repo.upsert(existing)

        llm = FakeLLM(responses=[_valid_json(role_title="Re-extracted")])
        uc = ExtractOpportunity(llm=llm, extractions=repo)

        result = await uc.execute(
            conversation_id=conv_id,
            source_message_id=None,
            message_body="msg",
            force=False,
        )
        assert result.role_title == "Re-extracted"
        assert len(llm.calls) == 1


class TestExtractOpportunityPromptOverride:
    """FR-14: a per-action (``extract``) prompt-override flows through to the LLM call."""

    async def test_override_template_reaches_the_llm_call(self) -> None:
        llm = FakeLLM(responses=[_valid_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(
            llm=llm,
            extractions=repo,
            prompt_override="OVERRIDE-MARKER pull from: {message}",
        )
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Globex senior role",
        )
        # The overridden template — with the message substituted — is what the model saw.
        assert "OVERRIDE-MARKER pull from: Globex senior role" in llm.calls[0]

    async def test_no_override_uses_builtin_prompt(self) -> None:
        llm = FakeLLM(responses=[_valid_json()])
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)  # prompt_override defaults None
        await uc.execute(
            conversation_id=_CONV_ID,
            source_message_id=_MSG_ID,
            message_body="Globex senior role",
        )
        # Built-in extraction prompt carries the JSON contract + the verbatim message.
        assert "JSON" in llm.calls[0]
        assert "Globex senior role" in llm.calls[0]


class TestExtractOpportunityCompanyBackstop:
    """FR-05 domain backstop: when the model names NO company at all, the sender's email
    domain fills recruiter_company — but only then, and never for a generic provider."""

    async def test_no_company_filled_from_sender_domain(self) -> None:
        llm = FakeLLM(
            responses=[_valid_json(hiring_company=None, recruiter_company=None)]
        )
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="Hi, Talent Partner here.",
            sender_email="mszlosarek@exadel.com",
        )
        assert result.hiring_company is None
        assert result.recruiter_company == "Exadel"

    async def test_model_company_is_not_overridden_by_domain(self) -> None:
        llm = FakeLLM(
            responses=[_valid_json(hiring_company="Globex Corp", recruiter_company=None)]
        )
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
            sender_email="someone@exadel.com",
        )
        # A model-found hiring company means the backstop does NOT fire.
        assert result.hiring_company == "Globex Corp"
        assert result.recruiter_company is None

    async def test_consumer_provider_sender_leaves_company_none(self) -> None:
        llm = FakeLLM(
            responses=[_valid_json(hiring_company=None, recruiter_company=None)]
        )
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
            sender_email="recruiter@gmail.com",
        )
        assert result.recruiter_company is None

    async def test_no_sender_leaves_company_none(self) -> None:
        llm = FakeLLM(
            responses=[_valid_json(hiring_company=None, recruiter_company=None)]
        )
        repo = InMemoryExtractionRepository()
        uc = ExtractOpportunity(llm=llm, extractions=repo)
        result = await uc.execute(
            conversation_id=uuid4(),
            source_message_id=None,
            message_body="msg",
        )
        assert result.recruiter_company is None
