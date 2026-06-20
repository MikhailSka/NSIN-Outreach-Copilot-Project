"""Pydantic v2 contract for the LLM's research-brief output (FR-06).

This is the **only** Pydantic model in the research application layer, and it
exists deliberately: the LLM is an external, untrusted system, so its raw JSON is
validated here before it is ever mapped to the domain ``Brief``. The DTO never
leaks past the use-case; the domain dataclass stays plain.

**Every field is optional/defaulted.** The model may legitimately omit any of
them (a thin company, no job link, nothing newsworthy), and the payload must
still parse cleanly to a non-fabricated value — an absent key becomes ``None`` /
``[]``, never invented data (FR-06: uncited claims are omitted). ``sources`` is
intentionally *not* an LLM field: citations come from the real web hits the
adapter returned, not from the model.
"""

from pydantic import BaseModel, Field


class BriefPayload(BaseModel):
    """Schema-validated LLM output for one company + position brief (FR-06)."""

    company_summary: str | None = None
    company_size: str | None = None
    news: list[str] = Field(default_factory=list)
    position_requirements: list[str] = Field(default_factory=list)
    position_responsibilities: list[str] = Field(default_factory=list)
    relevance_notes: str | None = None
    fit_flags: list[str] = Field(default_factory=list)
