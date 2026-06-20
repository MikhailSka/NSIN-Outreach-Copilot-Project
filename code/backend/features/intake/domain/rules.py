"""Pure domain rules for the intake feature (FR-03 / FR-04).

No I/O, no SQLAlchemy, no FastAPI — only stdlib, the shared errors, and the intake
domain model. This is the single source of truth for the two decisions intake
makes: (FR-03) a pasted message body must contain non-whitespace content, and
(FR-04) whether a classified message enters the active pipeline. Use-cases
(application layer) call these; the HTTP boundary maps the raised
:class:`ValidationError` to a 422.
"""

from features.intake.domain.models import ClassificationResult
from shared.db.enums import MessageCategory
from shared.errors import ValidationError

# FR-04: below this confidence a NON-recruitment ``other`` (genuinely ambiguous) verdict
# is treated as uncertain, so the message is included for human review (recall bias).
_DEFAULT_INCLUDE_THRESHOLD = 0.6


def should_include(
    result: ClassificationResult, threshold: float = _DEFAULT_INCLUDE_THRESHOLD
) -> bool:
    """Decide whether a classified message enters the active pipeline (FR-04).

    A recruitment verdict is always included. For a NON-recruitment verdict, only a
    GENUINELY AMBIGUOUS one — category ``other`` with ``confidence`` strictly below
    ``threshold`` — is rescued (kept for human review). Any specific noise bucket
    (``job_alert`` / ``survey`` / ``invoice`` / ``marketplace`` / ``newsletter`` /
    ``sales`` / ``personal``), and a *confident* ``other``, is trusted and excluded —
    read and discarded, never stored.

    This is the precision-tightened FR-04 gate. The earlier rule rescued ANY
    low-confidence message, which — with a weak local model — waved product ads,
    promotions, and transactional notifications into the pipeline. The classifier now
    sees the sender + subject and buckets that noise reliably, so the recall valve only
    needs to protect the truly-uncertain "is a person reaching out?" case (category
    ``other``), never a message the model could already place in a noise bucket.
    FR-04 still biases to recall for that genuinely-ambiguous case.
    """
    if result.is_recruitment:
        return True
    if result.category == MessageCategory.other:
        return result.confidence < threshold
    return False


def normalize_paste_body(body: str) -> str:
    """Strip surrounding whitespace from a pasted message body (FR-03).

    Internal whitespace (the line breaks of a multi-line recruiter message) is
    preserved verbatim — only the leading/trailing edges are trimmed.

    Raises :class:`ValidationError` when the body is empty or whitespace-only, so the
    intake never opens a conversation around an empty message.
    """
    stripped = body.strip()
    if not stripped:
        raise ValidationError("Message body cannot be empty")
    return stripped
