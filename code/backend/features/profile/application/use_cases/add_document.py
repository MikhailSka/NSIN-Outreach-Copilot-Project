"""AddDocument use case (FR-01 / RW-3).

Extracts text from an uploaded grounding document (CV, cover letter, or other),
rejects empty/garbled parses, and stores it as a NEW active document. Unlike the
old single-profile flow, this NEVER deactivates existing documents — every active
document feeds the AI grounding. Depends only on the outbound ports — no
SQLAlchemy, no FastAPI — so it is unit-tested with in-memory fakes.
"""

from features.profile.application.ports.outbound import (
    DocumentTextExtractor,
    ProfileRepository,
)
from features.profile.domain.models import Profile
from shared.db.enums import ProfileDocType, ProfileFormat
from shared.errors import ValidationError


class AddDocument:
    """Store an uploaded grounding document (CV / cover letter / other)."""

    def __init__(
        self, extractor: DocumentTextExtractor, documents: ProfileRepository
    ) -> None:
        self._extractor = extractor
        self._documents = documents

    async def execute(
        self,
        *,
        filename: str,
        fmt: ProfileFormat,
        content: bytes,
        doc_type: ProfileDocType = ProfileDocType.cv,
    ) -> Profile:
        text = self._extractor.extract(content, fmt)
        if not text.strip():
            # FR-01: scanned/garbled document (empty parsed text) → warn, do not store.
            raise ValidationError(
                "Could not extract any text from the document; "
                "please upload a text-based file"
            )
        # RW-3: keep ALL documents — a new upload is simply added (active) alongside
        # the existing ones; nothing is deactivated.
        return await self._documents.add(
            Profile(
                filename=filename,
                fmt=fmt,
                raw_text=text,
                doc_type=doc_type,
                is_active=True,
            )
        )
