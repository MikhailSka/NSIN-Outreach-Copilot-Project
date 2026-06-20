"""Unit tests for build_classification_prompt (FR-04 application prompts).

The prompt builder is a pure function that takes a message body and returns a
non-empty string containing the verbatim body and the word "JSON" (so the model
returns a parseable object). Tests assert the contract, not exact wording.
"""

from features.intake.application.prompts import build_classification_prompt


class TestBuildClassificationPromptContract:
    def test_returns_non_empty_string(self) -> None:
        result = build_classification_prompt("Hi, we have a role for you.")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_contains_json_keyword(self) -> None:
        result = build_classification_prompt("Invoice attached.")
        assert "JSON" in result

    def test_contains_message_body(self) -> None:
        body = "Cześć! Mamy ofertę pracy dla Ciebie 🎯"
        result = build_classification_prompt(body)
        assert body in result

    def test_empty_body_still_returns_prompt(self) -> None:
        result = build_classification_prompt("")
        assert isinstance(result, str)
        assert "JSON" in result


class TestBuildClassificationPromptOverride:
    """FR-14: the ``filter`` action's per-action prompt override."""

    def test_override_template_is_used_with_message_token(self) -> None:
        body = "We have a role for you."
        result = build_classification_prompt(
            body, override="Is this a job? {message}"
        )
        assert result == "Is this a job? We have a role for you."

    def test_override_without_token_still_includes_the_message(self) -> None:
        # An override that forgets {message} must NOT drop the body to classify.
        body = "Invoice #42 attached."
        result = build_classification_prompt(body, override="Decide relevance.")
        assert "Decide relevance." in result
        assert body in result

    def test_no_override_uses_builtin_prompt(self) -> None:
        # override=None → the built-in instruction (contains the JSON contract).
        result = build_classification_prompt("hi", override=None)
        assert "JSON" in result
        assert "relevance gate" in result
