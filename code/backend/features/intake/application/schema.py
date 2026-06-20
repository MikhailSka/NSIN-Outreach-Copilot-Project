"""Pydantic v2 contract for the FR-04 classifier's output.

This is the **only** Pydantic model in the intake application layer, and it exists
deliberately: the LLM is an external, untrusted system, so its raw JSON is validated
here before it is ever mapped to the domain :class:`ClassificationResult`. The domain
dataclass stays plain; this DTO never leaks past the use-case.

``confidence`` is bounded to [0, 1] (``Field(ge=0, le=1)``) to mirror the
``decimal(3,2)`` 0.00–1.00 column the verdict is persisted into (FR-04 data
requirements). ``category`` is typed as the shared :class:`MessageCategory` StrEnum;
Pydantic coerces the string value (e.g. ``"invoice"``) to the member and rejects
unknown labels, so a malformed category triggers the use-case's retry.
"""

from pydantic import BaseModel, Field

from shared.db.enums import MessageCategory


class ClassificationPayload(BaseModel):
    """Schema-validated LLM output for the FR-04 relevance gate."""

    is_recruitment: bool
    category: MessageCategory
    confidence: float = Field(ge=0, le=1)
