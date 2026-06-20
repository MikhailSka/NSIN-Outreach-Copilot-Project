"""Unit tests for the FileDocumentExtractor adapter (FR-01).

Tests:
- Markdown bytes are decoded to text correctly.
- A real docx file created in-test with python-docx round-trips its text.

NOTE: A real PDF round-trip test is skipped because it requires poppler/pdftotext
or a similar native binary to be present in the test environment, which is not
guaranteed. The test is documented here for future CI environments that
can provide the dependency.
"""

import io

import pytest

from features.profile.adapters.outbound.document_extractor import FileDocumentExtractor
from shared.db.enums import ProfileFormat


# ---------------------------------------------------------------------------
# Markdown extraction
# ---------------------------------------------------------------------------


class TestMarkdownExtraction:
    def test_markdown_bytes_decoded_to_text(self) -> None:
        extractor = FileDocumentExtractor()
        content = b"# My CV\n\nI am a software engineer.\n"
        result = extractor.extract(content, ProfileFormat.md)
        assert "My CV" in result
        assert "software engineer" in result

    def test_markdown_preserves_body_text(self) -> None:
        extractor = FileDocumentExtractor()
        text = "Experience: 5 years in cloud architecture"
        result = extractor.extract(text.encode("utf-8"), ProfileFormat.md)
        assert text in result

    def test_markdown_utf8_unicode_characters(self) -> None:
        extractor = FileDocumentExtractor()
        content = "Mikhail Skarakhodau — Архитектор систем".encode("utf-8")
        result = extractor.extract(content, ProfileFormat.md)
        assert "Mikhail" in result

    def test_markdown_empty_bytes_returns_empty_or_whitespace(self) -> None:
        extractor = FileDocumentExtractor()
        result = extractor.extract(b"", ProfileFormat.md)
        assert isinstance(result, str)
        # Should not raise; empty or just whitespace is valid return.
        assert result.strip() == ""


# ---------------------------------------------------------------------------
# DOCX extraction — create a real docx in-test with python-docx
# ---------------------------------------------------------------------------


class TestDocxExtraction:
    @pytest.fixture()
    def sample_docx_bytes(self) -> bytes:
        """Create a minimal valid .docx file in memory using python-docx."""
        docx = pytest.importorskip("docx")  # skip if python-docx not installed
        from docx import Document  # type: ignore[import-untyped]

        doc = Document()
        doc.add_heading("Curriculum Vitae", level=1)
        doc.add_paragraph("10 years of experience in enterprise architecture.")
        doc.add_paragraph("Skills: Python, Azure, SAP B1.")
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def test_docx_round_trip_heading(self, sample_docx_bytes: bytes) -> None:
        extractor = FileDocumentExtractor()
        result = extractor.extract(sample_docx_bytes, ProfileFormat.docx)
        assert "Curriculum Vitae" in result

    def test_docx_round_trip_paragraph_text(self, sample_docx_bytes: bytes) -> None:
        extractor = FileDocumentExtractor()
        result = extractor.extract(sample_docx_bytes, ProfileFormat.docx)
        assert "enterprise architecture" in result

    def test_docx_round_trip_skills_paragraph(self, sample_docx_bytes: bytes) -> None:
        extractor = FileDocumentExtractor()
        result = extractor.extract(sample_docx_bytes, ProfileFormat.docx)
        assert "Python" in result

    def test_docx_returns_non_empty_string(self, sample_docx_bytes: bytes) -> None:
        extractor = FileDocumentExtractor()
        result = extractor.extract(sample_docx_bytes, ProfileFormat.docx)
        assert result.strip() != ""


# ---------------------------------------------------------------------------
# PDF extraction — skipped (requires native binary in environment)
# ---------------------------------------------------------------------------


@pytest.mark.skip(
    reason=(
        "PDF extraction requires poppler/pdftotext or a PDF library with "
        "native binaries; not guaranteed in the CI environment. "
        "Enable once the deployment image includes the required tooling."
    )
)
def test_pdf_extraction_skipped_pending_native_binary() -> None:
    """Placeholder: real PDF round-trip to be enabled in a future increment."""
