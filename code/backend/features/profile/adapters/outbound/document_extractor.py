"""Document text extraction adapter (ADR-003).

Implements ``DocumentTextExtractor`` using ``pypdf`` for PDFs and ``python-docx``
for DOCX; Markdown is a straight UTF-8 decode. This is the only layer that imports
the parsing libraries — the application core stays library-agnostic. Extraction is
synchronous (CPU-bound parsing), matching the port contract.
"""

import io

import docx
import pypdf

from shared.db.enums import ProfileFormat


class FileDocumentExtractor:
    """Implements ``...ports.outbound.DocumentTextExtractor``."""

    def extract(self, content: bytes, fmt: ProfileFormat) -> str:
        if fmt is ProfileFormat.pdf:
            return self._extract_pdf(content)
        if fmt is ProfileFormat.docx:
            return self._extract_docx(content)
        # ProfileFormat.md — plain UTF-8 text.
        return content.decode("utf-8", errors="replace")

    @staticmethod
    def _extract_pdf(content: bytes) -> str:
        reader = pypdf.PdfReader(io.BytesIO(content))
        pages = (page.extract_text() for page in reader.pages)
        return "\n".join(text for text in pages if text)

    @staticmethod
    def _extract_docx(content: bytes) -> str:
        document = docx.Document(io.BytesIO(content))
        return "\n".join(para.text for para in document.paragraphs)
