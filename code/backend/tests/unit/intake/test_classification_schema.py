"""Unit tests for the FR-04 ClassificationPayload schema (Pydantic v2).

The payload is the untrusted boundary for the relevance-gate classifier's raw
JSON output. Tests validate that:
- A fully populated valid JSON is accepted.
- ``is_recruitment`` and ``category`` are required.
- ``category`` coerces from its string value to the MessageCategory enum and
  rejects unknown labels.
- ``confidence`` is bounded to [0, 1] (the decimal(3,2) range, FR-04).
"""

import json

import pytest
from pydantic import ValidationError

# Production module under test — does not exist yet (RED).
from features.intake.application.schema import ClassificationPayload
from shared.db.enums import MessageCategory


def _valid_payload(**overrides: object) -> dict:
    base: dict = {
        "is_recruitment": True,
        "category": "recruitment",
        "confidence": 0.92,
    }
    base.update(overrides)
    return base


def _json(**overrides: object) -> str:
    return json.dumps(_valid_payload(**overrides))


class TestClassificationPayloadValid:
    def test_accepts_full_valid_json(self) -> None:
        payload = ClassificationPayload.model_validate_json(_json())
        assert payload.is_recruitment is True

    def test_category_coerces_to_enum(self) -> None:
        payload = ClassificationPayload.model_validate_json(_json())
        assert payload.category is MessageCategory.recruitment

    def test_confidence_round_trips(self) -> None:
        payload = ClassificationPayload.model_validate_json(_json(confidence=0.5))
        assert payload.confidence == 0.5

    def test_invoice_category_coerces(self) -> None:
        payload = ClassificationPayload.model_validate(
            _valid_payload(is_recruitment=False, category="invoice")
        )
        assert payload.category is MessageCategory.invoice
        assert payload.is_recruitment is False

    def test_job_alert_category_coerces(self) -> None:
        # FR-04 item 6: job-themed automation buckets.
        payload = ClassificationPayload.model_validate(
            _valid_payload(is_recruitment=False, category="job_alert")
        )
        assert payload.category is MessageCategory.job_alert

    def test_survey_category_coerces(self) -> None:
        payload = ClassificationPayload.model_validate(
            _valid_payload(is_recruitment=False, category="survey")
        )
        assert payload.category is MessageCategory.survey


class TestClassificationPayloadRequiredFields:
    def test_missing_is_recruitment_raises(self) -> None:
        data = _valid_payload()
        del data["is_recruitment"]
        with pytest.raises(ValidationError):
            ClassificationPayload.model_validate(data)

    def test_missing_category_raises(self) -> None:
        data = _valid_payload()
        del data["category"]
        with pytest.raises(ValidationError):
            ClassificationPayload.model_validate(data)

    def test_unknown_category_raises(self) -> None:
        with pytest.raises(ValidationError):
            ClassificationPayload.model_validate(_valid_payload(category="spam"))


class TestClassificationPayloadConfidenceBounds:
    def test_confidence_zero_accepted(self) -> None:
        payload = ClassificationPayload.model_validate(_valid_payload(confidence=0.0))
        assert payload.confidence == 0.0

    def test_confidence_one_accepted(self) -> None:
        payload = ClassificationPayload.model_validate(_valid_payload(confidence=1.0))
        assert payload.confidence == 1.0

    def test_confidence_above_one_raises(self) -> None:
        with pytest.raises(ValidationError):
            ClassificationPayload.model_validate(_valid_payload(confidence=1.5))

    def test_confidence_below_zero_raises(self) -> None:
        with pytest.raises(ValidationError):
            ClassificationPayload.model_validate(_valid_payload(confidence=-0.1))
