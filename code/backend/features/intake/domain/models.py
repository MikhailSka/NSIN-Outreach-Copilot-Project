"""Domain model for the intake feature (FR-04 relevance gate).

PURE domain layer (ADR-003 hexagonal boundary): a frozen dataclass with **no**
SQLAlchemy, FastAPI, or Pydantic imports. The only permitted import is
``shared.db.enums`` — plain :class:`enum.StrEnum` value objects, not persistence.

This is the relevance gate's verdict on a single message: *is this recruitment
outreach at all?* (FR-04). It carries the AI classification plus an audit field
(``classified_by``) recording who produced it — the model id ``"llm"`` on success
or the sentinel ``"unavailable"`` when the classifier could not be reached and the
gate fell back to its include-by-default (FR-04 error path). It is mapped onto the
tracking ``Message`` classification columns by the wiring that uses this gate.
"""

from dataclasses import dataclass

from shared.db.enums import MessageCategory


@dataclass(frozen=True, slots=True)
class ClassificationResult:
    """The relevance-gate verdict for one message (FR-04).

    ``is_recruitment`` is the hard gate; ``category`` records *why* a message was
    skipped when it is not recruitment; ``confidence`` (0–1) drives the borderline
    include-when-uncertain rule (see :func:`...rules.should_include`);
    ``classified_by`` is ``"llm"`` for a model verdict or ``"unavailable"`` for the
    include-by-default fallback when the classifier failed.
    """

    is_recruitment: bool
    category: MessageCategory
    confidence: float
    classified_by: str
