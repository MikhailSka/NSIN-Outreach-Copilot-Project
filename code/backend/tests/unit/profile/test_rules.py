"""Unit tests for features.profile.domain.rules (FR-01).

Covers:
- parse_profile_format: accepted strings (case-insensitive), "markdown" alias,
  unknown values raise ValidationError listing accepted formats.
- infer_format_from_filename: accepted extensions, unknown extension raises
  ValidationError listing accepted formats.
"""

import pytest

from features.profile.domain.rules import (
    ACCEPTED_FORMATS,
    infer_format_from_filename,
    parse_profile_format,
)
from shared.db.enums import ProfileFormat
from shared.errors import ValidationError


# ---------------------------------------------------------------------------
# parse_profile_format — accepted inputs
# ---------------------------------------------------------------------------


class TestParseProfileFormatAccepted:
    def test_pdf_lowercase(self) -> None:
        assert parse_profile_format("pdf") == ProfileFormat.pdf

    def test_docx_lowercase(self) -> None:
        assert parse_profile_format("docx") == ProfileFormat.docx

    def test_md_lowercase(self) -> None:
        assert parse_profile_format("md") == ProfileFormat.md

    def test_pdf_uppercase(self) -> None:
        assert parse_profile_format("PDF") == ProfileFormat.pdf

    def test_docx_mixed_case(self) -> None:
        assert parse_profile_format("Docx") == ProfileFormat.docx

    def test_md_uppercase(self) -> None:
        assert parse_profile_format("MD") == ProfileFormat.md

    def test_markdown_alias_lowercase(self) -> None:
        """'markdown' is an accepted alias for 'md'."""
        assert parse_profile_format("markdown") == ProfileFormat.md

    def test_markdown_alias_uppercase(self) -> None:
        assert parse_profile_format("MARKDOWN") == ProfileFormat.md

    def test_markdown_alias_mixed(self) -> None:
        assert parse_profile_format("Markdown") == ProfileFormat.md


class TestParseProfileFormatRejected:
    def test_unknown_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            parse_profile_format("txt")

    def test_error_message_lists_accepted_formats(self) -> None:
        with pytest.raises(ValidationError, match="accepted: pdf, docx, md"):
            parse_profile_format("exe")

    def test_empty_string_raises(self) -> None:
        with pytest.raises(ValidationError):
            parse_profile_format("")

    def test_csv_raises(self) -> None:
        with pytest.raises(ValidationError):
            parse_profile_format("csv")

    def test_xlsx_raises(self) -> None:
        with pytest.raises(ValidationError):
            parse_profile_format("xlsx")

    def test_none_raises(self) -> None:
        with pytest.raises((ValidationError, AttributeError, TypeError)):
            parse_profile_format(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# infer_format_from_filename — accepted extensions
# ---------------------------------------------------------------------------


class TestInferFormatFromFilenameAccepted:
    def test_pdf_extension(self) -> None:
        assert infer_format_from_filename("cv.pdf") == ProfileFormat.pdf

    def test_docx_extension(self) -> None:
        assert infer_format_from_filename("resume.docx") == ProfileFormat.docx

    def test_md_extension(self) -> None:
        assert infer_format_from_filename("profile.md") == ProfileFormat.md

    def test_pdf_uppercase_extension(self) -> None:
        assert infer_format_from_filename("CV.PDF") == ProfileFormat.pdf

    def test_docx_uppercase_extension(self) -> None:
        assert infer_format_from_filename("Resume.DOCX") == ProfileFormat.docx

    def test_md_uppercase_extension(self) -> None:
        assert infer_format_from_filename("Notes.MD") == ProfileFormat.md

    def test_filename_with_dots_in_name(self) -> None:
        """Dots in the stem should not confuse extension detection."""
        assert infer_format_from_filename("my.cv.2024.pdf") == ProfileFormat.pdf

    def test_path_with_directories_ignored(self) -> None:
        """Only the final extension matters."""
        assert infer_format_from_filename("uploads/user/cv.docx") == ProfileFormat.docx


class TestInferFormatFromFilenameRejected:
    def test_txt_extension_raises(self) -> None:
        with pytest.raises(ValidationError):
            infer_format_from_filename("notes.txt")

    def test_exe_extension_raises(self) -> None:
        with pytest.raises(ValidationError, match="accepted: pdf, docx, md"):
            infer_format_from_filename("virus.exe")

    def test_no_extension_raises(self) -> None:
        with pytest.raises(ValidationError):
            infer_format_from_filename("cv_no_ext")

    def test_png_raises(self) -> None:
        with pytest.raises(ValidationError):
            infer_format_from_filename("screenshot.png")

    def test_empty_filename_raises(self) -> None:
        with pytest.raises((ValidationError, ValueError)):
            infer_format_from_filename("")


# ---------------------------------------------------------------------------
# ACCEPTED_FORMATS constant
# ---------------------------------------------------------------------------


class TestAcceptedFormatsConstant:
    def test_contains_expected_values(self) -> None:
        assert set(ACCEPTED_FORMATS) == {"pdf", "docx", "md"}
