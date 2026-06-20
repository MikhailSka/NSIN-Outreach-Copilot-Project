"""Domain models for the research feature (FR-06).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or Pydantic imports. They hold whatever free web research
plus the LLM could synthesize about the **real** hiring company and the specific
role; absent information stays ``None`` / empty — the model **never fabricates**
(FR-06: every web claim carries a source, uncited claims are omitted).

``Source`` is a cited reference ``{title, url}`` persisted with the brief;
``WebSource`` adds the search ``snippet`` and is the in-memory shape returned by
the web port (it never reaches persistence directly). ``Brief`` is 1:1 with a
conversation.

Why server-managed fields are ``| None`` with a default: ``id`` and
``generated_at`` are assigned by PostgreSQL. A caller constructs an instance
*without* them; the repository persists it and returns a **new** frozen instance
with those fields populated. Mutate via :func:`dataclasses.replace` — the domain
stays immutable. List defaults use ``field(default_factory=list)`` so instances
never share a list.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Source:
    """A cited reference for a brief claim (FR-06 ``sources``: ``{title, url}``)."""

    title: str
    url: str


@dataclass(frozen=True, slots=True)
class WebSource:
    """A raw web search hit returned by the web port: title, url, and a snippet.

    The ``snippet`` feeds the LLM prompt as grounding context; only ``title`` and
    ``url`` survive into the persisted :class:`Source` list.
    """

    title: str
    url: str
    snippet: str = ""


@dataclass(frozen=True, slots=True)
class Brief:
    """Company + position research brief for one conversation (FR-06).

    ``researched_company`` is the **real** employer (the client when the message
    came via an agency). ``sources`` cite every web-grounded claim;
    ``relevance_notes`` map the role's requirements to profile-backed evidence and
    ``fit_flags`` record gaps or degradation (e.g. ``"limited research"``,
    ``"position link unreachable"``) consumed by FR-08.
    """

    conversation_id: UUID
    researched_company: str
    company_summary: str | None = None
    company_size: str | None = None
    news: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    position_source_url: str | None = None
    position_requirements: list[str] = field(default_factory=list)
    position_responsibilities: list[str] = field(default_factory=list)
    relevance_notes: str | None = None
    fit_flags: list[str] = field(default_factory=list)
    # Server-assigned on persist.
    id: UUID | None = None
    generated_at: datetime | None = None
