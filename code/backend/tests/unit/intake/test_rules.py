"""Unit tests for features.intake.domain.rules (FR-03).

Tests cover:
- normalize_paste_body: strips leading/trailing whitespace and returns the
  cleaned string.
- normalize_paste_body: raises ValidationError when body is empty string,
  whitespace-only string, or string of mixed whitespace characters.
"""

import pytest

from features.intake.domain.rules import normalize_paste_body
from shared.errors import ValidationError


# ---------------------------------------------------------------------------
# normalize_paste_body — valid input
# ---------------------------------------------------------------------------


class TestNormalizePasteBodyValid:
    def test_plain_text_returned_unchanged_content(self) -> None:
        result = normalize_paste_body("Hello, I have a role for you.")
        assert result == "Hello, I have a role for you."

    def test_strips_leading_whitespace(self) -> None:
        result = normalize_paste_body("   leading spaces")
        assert result == "leading spaces"

    def test_strips_trailing_whitespace(self) -> None:
        result = normalize_paste_body("trailing spaces   ")
        assert result == "trailing spaces"

    def test_strips_both_sides(self) -> None:
        result = normalize_paste_body("  both sides  ")
        assert result == "both sides"

    def test_strips_newlines_from_edges(self) -> None:
        result = normalize_paste_body("\nHi Mikhail,\n\nWe have a role.\n")
        assert result == "Hi Mikhail,\n\nWe have a role."

    def test_preserves_internal_whitespace(self) -> None:
        body = "Line 1\n\nLine 2\n\tTabbed line"
        result = normalize_paste_body(body)
        assert result == body

    def test_preserves_internal_multiple_spaces(self) -> None:
        body = "word1   word2"
        result = normalize_paste_body(body)
        assert result == body

    def test_single_word_returned_as_is(self) -> None:
        result = normalize_paste_body("Hi")
        assert result == "Hi"

    def test_unicode_content_preserved(self) -> None:
        body = "Cześć! Mamy ofertę dla Ciebie 🎯"
        result = normalize_paste_body(body)
        assert result == body

    def test_returns_str_type(self) -> None:
        result = normalize_paste_body("some text")
        assert isinstance(result, str)


# ---------------------------------------------------------------------------
# normalize_paste_body — invalid input raises ValidationError
# ---------------------------------------------------------------------------


class TestNormalizePasteBodyInvalid:
    def test_empty_string_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("")

    def test_single_space_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body(" ")

    def test_multiple_spaces_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("     ")

    def test_newline_only_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("\n")

    def test_tab_only_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("\t")

    def test_mixed_whitespace_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("  \n\t  \n")

    def test_carriage_return_only_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            normalize_paste_body("\r\n")

    def test_validation_error_message_mentions_empty(self) -> None:
        with pytest.raises(ValidationError, match="empty"):
            normalize_paste_body("   ")

    def test_raises_app_validation_error_not_value_error(self) -> None:
        """Confirm it's the shared ValidationError, not a built-in ValueError."""
        from shared.errors import ValidationError as AppValidationError

        with pytest.raises(AppValidationError):
            normalize_paste_body("")
