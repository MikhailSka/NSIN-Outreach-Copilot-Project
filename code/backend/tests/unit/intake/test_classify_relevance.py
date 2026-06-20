"""Unit tests for the ClassifyRelevance use-case (FR-04 relevance gate).

All tests use ``FakeLLM`` (scripted responses, no live model). ClassifyRelevance
calls the LLM, validates the raw JSON with ``ClassificationPayload`` (one retry),
and maps it onto a ``ClassificationResult``. The hard FR-04 rule: an unavailable
or persistently-malformed classifier must NEVER raise — it returns a default that
keeps a possible opportunity in the pipeline (is_recruitment=True, confidence 0.0,
classified_by="unavailable").

Scenarios:
- Valid recruitment JSON → ClassificationResult(is_recruitment=True, recruitment, "llm").
- Valid invoice JSON → is_recruitment False, category invoice.
- Retry (bad-then-valid) → succeeds with exactly two generate calls.
- Persistent failure (two bad) → unavailable default; does NOT raise.
- Provider error (LLM raises) → unavailable default; does NOT raise.
"""

import json

import pytest

# Production module under test — does not exist yet (RED).
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.domain.models import ClassificationResult
from shared.db.enums import MessageCategory
from shared.errors import ProviderError
from shared.llm.adapters.fake import FakeLLM

pytestmark = pytest.mark.asyncio


_MESSAGE = "Hi Mikhail, we have a Staff Engineer role and would love to chat."


def _recruitment_json(**overrides: object) -> str:
    base: dict = {"is_recruitment": True, "category": "recruitment", "confidence": 0.9}
    base.update(overrides)
    return json.dumps(base)


def _invoice_json(**overrides: object) -> str:
    base: dict = {"is_recruitment": False, "category": "invoice", "confidence": 0.97}
    base.update(overrides)
    return json.dumps(base)


class _RaisingLLM:
    """A provider that always fails at runtime (FR-04 'classifier unavailable')."""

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
# Happy path — valid recruitment / invoice JSON
# ---------------------------------------------------------------------------


class TestClassifyRelevanceRecruitment:
    async def test_returns_classification_result(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert isinstance(result, ClassificationResult)

    async def test_is_recruitment_true(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.is_recruitment is True

    async def test_category_is_recruitment(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.category is MessageCategory.recruitment

    async def test_confidence_parsed(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json(confidence=0.85)])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.confidence == 0.85

    async def test_classified_by_is_llm(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.classified_by == "llm"

    async def test_exactly_one_llm_call_on_success(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert len(llm.calls) == 1

    async def test_message_body_in_prompt(self) -> None:
        llm = FakeLLM(responses=[_recruitment_json()])
        await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert _MESSAGE in llm.calls[0]


class TestClassifyRelevanceNonRecruitment:
    async def test_invoice_is_not_recruitment(self) -> None:
        llm = FakeLLM(responses=[_invoice_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body="Invoice #42 due.")
        assert result.is_recruitment is False

    async def test_invoice_category(self) -> None:
        llm = FakeLLM(responses=[_invoice_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body="Invoice #42 due.")
        assert result.category is MessageCategory.invoice

    async def test_invoice_classified_by_llm(self) -> None:
        llm = FakeLLM(responses=[_invoice_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body="Invoice #42 due.")
        assert result.classified_by == "llm"


class TestClassifyRelevanceJobAdjacentAutomation:
    """FR-04 item 6: job-THEMED automation (a job-alert digest, a feedback survey)
    is classified non-recruitment with its own category — not 'recruitment'."""

    async def test_job_alert_digest_is_not_recruitment(self) -> None:
        body = (
            "You joined the Capgemini Talent Community. You will receive these every "
            "7 days. Your Job Alert matched: Senior BA, Azure Architect… Manage your Job Alerts."
        )
        llm = FakeLLM(
            responses=[json.dumps(
                {"is_recruitment": False, "category": "job_alert", "confidence": 0.93}
            )]
        )
        result = await ClassifyRelevance(llm=llm).execute(message_body=body)
        assert result.is_recruitment is False
        assert result.category is MessageCategory.job_alert

    async def test_feedback_survey_category(self) -> None:
        llm = FakeLLM(
            responses=[json.dumps(
                {"is_recruitment": False, "category": "survey", "confidence": 0.9}
            )]
        )
        result = await ClassifyRelevance(llm=llm).execute(
            message_body="Share your opinion about your conversation with our consultant."
        )
        assert result.is_recruitment is False
        assert result.category is MessageCategory.survey


# ---------------------------------------------------------------------------
# Retry — broken JSON then valid JSON
# ---------------------------------------------------------------------------


class TestClassifyRelevanceRetry:
    async def test_retry_succeeds_on_second_call(self) -> None:
        llm = FakeLLM(responses=["{ broken", _recruitment_json()])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.is_recruitment is True
        assert result.classified_by == "llm"

    async def test_retry_makes_exactly_two_llm_calls(self) -> None:
        llm = FakeLLM(responses=["{ broken", _recruitment_json()])
        await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert len(llm.calls) == 2

    async def test_retry_values_from_second_response(self) -> None:
        llm = FakeLLM(responses=["nope", _invoice_json(category="newsletter")])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.category is MessageCategory.newsletter


# ---------------------------------------------------------------------------
# Persistent failure — both responses invalid → unavailable default, no raise
# ---------------------------------------------------------------------------


class TestClassifyRelevancePersistentFailure:
    async def test_does_not_raise(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert isinstance(result, ClassificationResult)

    async def test_defaults_to_recruitment_true(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.is_recruitment is True

    async def test_default_category_other(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.category is MessageCategory.other

    async def test_default_confidence_zero(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.confidence == 0.0

    async def test_default_classified_by_unavailable(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.classified_by == "unavailable"

    async def test_exactly_two_llm_calls(self) -> None:
        llm = FakeLLM(responses=["nope", "still bad"])
        await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert len(llm.calls) == 2


# ---------------------------------------------------------------------------
# Provider error — LLM raises → unavailable default, no raise
# ---------------------------------------------------------------------------


class TestClassifyRelevanceProviderError:
    async def test_provider_error_does_not_propagate(self) -> None:
        llm = _RaisingLLM()
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert isinstance(result, ClassificationResult)

    async def test_provider_error_returns_unavailable_default(self) -> None:
        llm = _RaisingLLM()
        result = await ClassifyRelevance(llm=llm).execute(message_body=_MESSAGE)
        assert result.is_recruitment is True
        assert result.category is MessageCategory.other
        assert result.confidence == 0.0
        assert result.classified_by == "unavailable"
