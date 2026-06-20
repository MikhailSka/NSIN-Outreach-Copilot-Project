"""Pydantic v2 contract for the LLM's draft output (FR-07).

This is the **only** Pydantic model in the drafting application layer, and it
exists deliberately: the LLM is an external, untrusted system, so its raw JSON is
validated here before it is ever mapped to the domain ``Draft``. The DTO never
leaks past the use-case; the domain dataclass stays plain.

``body`` is required and must be non-empty (``min_length=1``) — a draft with no
text is useless, so an empty/missing body fails validation and triggers the
use-case's single retry. ``included_points`` is optional and defaults to ``[]``:
the model may legitimately ground no explicit fit points, but it must never omit
the body.
"""

from pydantic import BaseModel, Field


class DraftPayload(BaseModel):
    """Schema-validated LLM output for one tailored reply draft (FR-07)."""

    body: str = Field(min_length=1)
    included_points: list[str] = Field(default_factory=list)
