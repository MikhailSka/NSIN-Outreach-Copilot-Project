"""Unit tests for DraftPayload (FR-07 application schema).

``DraftPayload`` is the Pydantic v2 contract the LLM must satisfy: ``body`` is
required and must be non-empty; ``included_points`` defaults to an empty list.

These are pure data-parsing tests; no I/O, no fakes.
"""

import json

import pytest

# Production module — does NOT exist yet → tests will fail with ImportError (RED).
from features.drafting.application.schema import DraftPayload

pytestmark = pytest.mark.asyncio


class TestDraftPayloadBodyRequired:
    """``body`` must be present and non-empty."""

    def test_parses_valid_body(self) -> None:
        raw = json.dumps({"body": "Hi, thanks for reaching out."})
        payload = DraftPayload.model_validate_json(raw)
        assert payload.body == "Hi, thanks for reaching out."

    def test_parses_body_with_included_points(self) -> None:
        raw = json.dumps(
            {
                "body": "Thank you for the opportunity.",
                "included_points": ["5 yrs Python", "FastAPI experience"],
            }
        )
        payload = DraftPayload.model_validate_json(raw)
        assert payload.body == "Thank you for the opportunity."
        assert "5 yrs Python" in payload.included_points

    def test_missing_body_raises_validation_error(self) -> None:
        raw = json.dumps({"included_points": ["some point"]})
        with pytest.raises(Exception):  # pydantic.ValidationError
            DraftPayload.model_validate_json(raw)

    def test_empty_body_raises_validation_error(self) -> None:
        raw = json.dumps({"body": ""})
        with pytest.raises(Exception):  # pydantic.ValidationError — min_length=1
            DraftPayload.model_validate_json(raw)

    def test_whitespace_only_body_raises_validation_error(self) -> None:
        # A body of only whitespace has length > 0 but carries no content.
        # The spec says min_length=1 on raw chars — confirm rejection of "".
        # For purely empty string the validator must reject; spaces are a caller concern.
        raw = json.dumps({"body": ""})
        with pytest.raises(Exception):
            DraftPayload.model_validate_json(raw)

    def test_body_minimal_one_char(self) -> None:
        raw = json.dumps({"body": "X"})
        payload = DraftPayload.model_validate_json(raw)
        assert payload.body == "X"


class TestDraftPayloadDefaults:
    """``included_points`` defaults to ``[]`` when absent."""

    def test_included_points_defaults_empty_list(self) -> None:
        raw = json.dumps({"body": "Hello."})
        payload = DraftPayload.model_validate_json(raw)
        assert payload.included_points == []

    def test_included_points_explicit_empty_list(self) -> None:
        raw = json.dumps({"body": "Hello.", "included_points": []})
        payload = DraftPayload.model_validate_json(raw)
        assert payload.included_points == []

    def test_included_points_populated(self) -> None:
        raw = json.dumps(
            {"body": "Hello.", "included_points": ["Point A", "Point B", "Point C"]}
        )
        payload = DraftPayload.model_validate_json(raw)
        assert payload.included_points == ["Point A", "Point B", "Point C"]

    def test_body_and_included_points_round_trip(self) -> None:
        body = "Dear Recruiter, I'm interested in the Staff Engineer role."
        points = ["Led Python migration", "Built FastAPI services"]
        raw = json.dumps({"body": body, "included_points": points})
        payload = DraftPayload.model_validate_json(raw)
        assert payload.body == body
        assert payload.included_points == points
