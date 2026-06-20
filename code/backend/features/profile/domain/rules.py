"""Pure domain rules for profile-format validation (FR-01).

No I/O, no SQLAlchemy, no FastAPI — only stdlib plus the shared enum/errors.
These functions are the single source of truth for "what counts as an accepted
experience document format", used by both the HTTP boundary and the extractor.
"""

import os

from shared.db.enums import ProfileDocType, ProfileFormat
from shared.errors import ValidationError

#: The human-facing accepted upload formats (matches the ``ProfileFormat`` enum).
ACCEPTED_FORMATS: tuple[str, ...] = ("pdf", "docx", "md")

_ACCEPTED_MESSAGE = "accepted: " + ", ".join(ACCEPTED_FORMATS)

#: The accepted grounding-document types (matches the ``ProfileDocType`` enum).
ACCEPTED_DOC_TYPES: tuple[str, ...] = ("cv", "cover_letter", "other")

_ACCEPTED_DOC_TYPE_MESSAGE = "accepted: " + ", ".join(ACCEPTED_DOC_TYPES)


def _reject(value: object) -> ValidationError:
    return ValidationError(f"Unsupported format '{value}'; {_ACCEPTED_MESSAGE}")


def parse_doc_type(value: str) -> ProfileDocType:
    """Map a doc-type string to :class:`ProfileDocType` (case-insensitive).

    Any value outside ``cv`` / ``cover_letter`` / ``other`` raises
    :class:`ValidationError` listing the accepted types (mapped to 422 at the
    boundary).
    """
    normalized = value.strip().lower()
    if normalized in ACCEPTED_DOC_TYPES:
        return ProfileDocType(normalized)
    raise ValidationError(
        f"Unsupported document type '{value}'; {_ACCEPTED_DOC_TYPE_MESSAGE}"
    )


def parse_profile_format(value: str) -> ProfileFormat:
    """Map a format string to :class:`ProfileFormat` (case-insensitive).

    ``"markdown"`` is an accepted alias for ``"md"``. Any other value raises
    :class:`ValidationError` listing the accepted formats.
    """
    normalized = value.strip().lower()
    if normalized == "markdown":
        return ProfileFormat.md
    if normalized in ACCEPTED_FORMATS:
        return ProfileFormat(normalized)
    raise _reject(value)


def infer_format_from_filename(filename: str) -> ProfileFormat:
    """Infer :class:`ProfileFormat` from a filename's extension.

    Only the final extension matters (directories and dots in the stem are
    ignored). ``.markdown`` maps to ``md``. A missing or unknown extension raises
    :class:`ValidationError` listing the accepted formats.
    """
    _, ext = os.path.splitext(filename)
    if not ext:
        raise _reject(filename)
    extension = ext.lstrip(".").lower()
    if extension == "markdown":
        return ProfileFormat.md
    if extension in ACCEPTED_FORMATS:
        return ProfileFormat(extension)
    raise _reject(filename)
