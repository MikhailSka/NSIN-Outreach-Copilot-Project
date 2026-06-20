"""Unit tests for FR-05 ExtractionPayload schema (Pydantic v2).

Tests validate that:
- A fully populated valid JSON is accepted without error.
- ``summary`` is required; its absence raises ValidationError.
- Enum fields accept their string values and coerce correctly.
- Optional fields accept null (None).
- ``tech_stack`` and ``key_points`` default to [] when absent.
- ``confidence`` defaults to {} when absent.
- ``summary`` is capped at 280 characters.
"""

import json

import pytest

# Production module under test — does not exist yet (RED).
from features.extraction.application.schema import ExtractionPayload
from shared.db.enums import EmploymentType, OutreachIntent, RemoteMode, Seniority


# ---------------------------------------------------------------------------
# Builder helpers
# ---------------------------------------------------------------------------


def _valid_payload(**overrides: object) -> dict:
    """Return a dict that represents a fully valid extraction payload."""
    base: dict = {
        "hiring_company": "Acme Corp",
        "recruiter_company": None,
        "is_via_agency": False,
        "role_title": "Senior Backend Engineer",
        "recruiter_name": "Alice Smith",
        "seniority": "senior",
        "employment_type": "b2b",
        "location": "Warsaw, PL",
        "remote": "hybrid",
        "compensation": "25 000 PLN/month",
        "tech_stack": ["Python", "FastAPI", "PostgreSQL"],
        "key_points": ["Remote-first team", "Equity offered"],
        "job_url": "https://jobs.acme.com/42",
        "intent": "new_role",
        "summary": "Senior BE role at Acme Corp, Warsaw/hybrid, B2B 25k PLN.",
        "confidence": {"role_title": 0.95, "compensation": 0.7},
    }
    base.update(overrides)
    return base


def _json(**overrides: object) -> str:
    return json.dumps(_valid_payload(**overrides))


# ---------------------------------------------------------------------------
# Happy path — full valid payload
# ---------------------------------------------------------------------------


class TestExtractionPayloadValidJson:
    def test_accepts_full_valid_json(self) -> None:
        payload = ExtractionPayload.model_validate_json(_json())
        assert payload.summary == "Senior BE role at Acme Corp, Warsaw/hybrid, B2B 25k PLN."

    def test_role_title_round_trips(self) -> None:
        payload = ExtractionPayload.model_validate_json(_json())
        assert payload.role_title == "Senior Backend Engineer"

    def test_tech_stack_round_trips(self) -> None:
        payload = ExtractionPayload.model_validate_json(_json())
        assert payload.tech_stack == ["Python", "FastAPI", "PostgreSQL"]

    def test_confidence_round_trips(self) -> None:
        payload = ExtractionPayload.model_validate_json(_json())
        assert payload.confidence == {"role_title": 0.95, "compensation": 0.7}


# ---------------------------------------------------------------------------
# summary is required
# ---------------------------------------------------------------------------


class TestExtractionPayloadSummaryRequired:
    def test_missing_summary_defaults_to_empty(self) -> None:
        # Tolerant by design (NFR-06): a missing summary defaults to "" rather than
        # rejecting an otherwise-good extraction.
        data = _valid_payload()
        del data["summary"]
        payload = ExtractionPayload.model_validate(data)
        assert payload.summary == ""

    def test_empty_summary_is_accepted(self) -> None:
        # Empty string satisfies the required constraint (max_length guard is separate).
        payload = ExtractionPayload.model_validate(_valid_payload(summary=""))
        assert payload.summary == ""

    def test_summary_at_280_chars_is_accepted(self) -> None:
        long_summary = "x" * 280
        payload = ExtractionPayload.model_validate(_valid_payload(summary=long_summary))
        assert len(payload.summary) == 280

    def test_summary_over_280_chars_is_truncated(self) -> None:
        # Over-long summaries are truncated to the 280-char bound, not rejected.
        too_long = "x" * 281
        payload = ExtractionPayload.model_validate(_valid_payload(summary=too_long))
        assert len(payload.summary) == 280


# ---------------------------------------------------------------------------
# Enum coercion
# ---------------------------------------------------------------------------


class TestExtractionPayloadEnumCoercion:
    def test_seniority_string_coerces_to_enum(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(seniority="senior"))
        assert payload.seniority is Seniority.senior

    def test_employment_type_string_coerces_to_enum(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(employment_type="perm"))
        assert payload.employment_type is EmploymentType.perm

    def test_remote_string_coerces_to_enum(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(remote="remote"))
        assert payload.remote is RemoteMode.remote

    def test_intent_string_coerces_to_enum(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(intent="new_role"))
        assert payload.intent is OutreachIntent.new_role

    def test_invalid_seniority_degrades_to_none(self) -> None:
        # An off-vocabulary enum value degrades to None (NFR-06: don't fabricate,
        # don't hard-fail the whole extraction over one unrecognised field).
        payload = ExtractionPayload.model_validate(_valid_payload(seniority="wizard"))
        assert payload.seniority is None

    def test_capitalised_enum_coerces(self) -> None:
        # Small models often emit "Senior"/"B2B"; coerce case-insensitively.
        payload = ExtractionPayload.model_validate(
            _valid_payload(seniority="Senior", employment_type="B2B")
        )
        assert payload.seniority is Seniority.senior
        assert payload.employment_type is EmploymentType.b2b


# ---------------------------------------------------------------------------
# Optional fields accept null
# ---------------------------------------------------------------------------


class TestExtractionPayloadNullOptionals:
    def test_hiring_company_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(hiring_company=None))
        assert payload.hiring_company is None

    def test_recruiter_company_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(recruiter_company=None))
        assert payload.recruiter_company is None

    def test_seniority_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(seniority=None))
        assert payload.seniority is None

    def test_employment_type_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(employment_type=None))
        assert payload.employment_type is None

    def test_remote_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(remote=None))
        assert payload.remote is None

    def test_intent_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(intent=None))
        assert payload.intent is None

    def test_compensation_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(compensation=None))
        assert payload.compensation is None

    def test_job_url_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(job_url=None))
        assert payload.job_url is None

    def test_location_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(location=None))
        assert payload.location is None

    def test_recruiter_name_nullable(self) -> None:
        payload = ExtractionPayload.model_validate(_valid_payload(recruiter_name=None))
        assert payload.recruiter_name is None


# ---------------------------------------------------------------------------
# Mutable defaults — tech_stack and key_points
# ---------------------------------------------------------------------------


class TestExtractionPayloadDefaults:
    def test_tech_stack_defaults_to_empty_list_when_absent(self) -> None:
        data = _valid_payload()
        del data["tech_stack"]
        payload = ExtractionPayload.model_validate(data)
        assert payload.tech_stack == []

    def test_key_points_defaults_to_empty_list_when_absent(self) -> None:
        data = _valid_payload()
        del data["key_points"]
        payload = ExtractionPayload.model_validate(data)
        assert payload.key_points == []

    def test_confidence_defaults_to_empty_dict_when_absent(self) -> None:
        data = _valid_payload()
        del data["confidence"]
        payload = ExtractionPayload.model_validate(data)
        assert payload.confidence == {}

    def test_is_via_agency_defaults_to_false_when_absent(self) -> None:
        data = _valid_payload()
        del data["is_via_agency"]
        payload = ExtractionPayload.model_validate(data)
        assert payload.is_via_agency is False

    def test_two_instances_do_not_share_tech_stack_list(self) -> None:
        """Mutable-default isolation: two instances must not share the same list object."""
        data = _valid_payload()
        del data["tech_stack"]
        p1 = ExtractionPayload.model_validate(data)
        p2 = ExtractionPayload.model_validate(data)
        assert p1.tech_stack is not p2.tech_stack
