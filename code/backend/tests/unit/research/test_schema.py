"""Unit tests for BriefPayload (FR-06 application schema).

All fields are optional/defaulted — the LLM may omit any of them and the
payload must still parse cleanly (no missing-field errors).

These are pure data-parsing tests; no I/O, no fakes.
"""

import json

import pytest

# Production module — does NOT exist yet → tests will fail with ImportError (RED).
from features.research.application.schema import BriefPayload

pytestmark = pytest.mark.asyncio


class TestBriefPayloadValidJSON:
    def test_parses_fully_populated_payload(self) -> None:
        raw = json.dumps(
            {
                "company_summary": "Acme Corp builds anvils.",
                "company_size": "1000-5000 employees",
                "news": ["Acme won Wile-E award 2025."],
                "position_requirements": ["Python", "FastAPI"],
                "position_responsibilities": ["Design APIs"],
                "relevance_notes": "Strong Python match.",
                "fit_flags": ["relocation required"],
            }
        )
        payload = BriefPayload.model_validate_json(raw)
        assert payload.company_summary == "Acme Corp builds anvils."

    def test_parses_company_size(self) -> None:
        raw = json.dumps({"company_size": "500-1000"})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.company_size == "500-1000"

    def test_parses_news_list(self) -> None:
        raw = json.dumps({"news": ["Item A", "Item B"]})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.news == ["Item A", "Item B"]

    def test_parses_position_requirements_list(self) -> None:
        raw = json.dumps({"position_requirements": ["Go", "Kubernetes"]})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.position_requirements == ["Go", "Kubernetes"]

    def test_parses_position_responsibilities_list(self) -> None:
        raw = json.dumps({"position_responsibilities": ["Lead backend", "Mentor juniors"]})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.position_responsibilities == ["Lead backend", "Mentor juniors"]

    def test_parses_relevance_notes(self) -> None:
        raw = json.dumps({"relevance_notes": "Matches 4/5 requirements."})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.relevance_notes == "Matches 4/5 requirements."

    def test_parses_fit_flags_list(self) -> None:
        raw = json.dumps({"fit_flags": ["limited research", "relocation required"]})
        payload = BriefPayload.model_validate_json(raw)
        assert payload.fit_flags == ["limited research", "relocation required"]


class TestBriefPayloadDefaults:
    """Every field is optional; absent fields yield None or an empty list."""

    def test_empty_json_object_parses(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload is not None

    def test_company_summary_defaults_none(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.company_summary is None

    def test_company_size_defaults_none(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.company_size is None

    def test_news_defaults_empty_list(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.news == []

    def test_position_requirements_defaults_empty_list(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.position_requirements == []

    def test_position_responsibilities_defaults_empty_list(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.position_responsibilities == []

    def test_relevance_notes_defaults_none(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.relevance_notes is None

    def test_fit_flags_defaults_empty_list(self) -> None:
        payload = BriefPayload.model_validate_json("{}")
        assert payload.fit_flags == []
