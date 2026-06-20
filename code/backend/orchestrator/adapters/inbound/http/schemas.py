"""Pydantic v2 response models for the orchestrator endpoints (RW-1 / ADR-006).

HTTP boundary DTOs — they never leak into the domain or application layers.

``AnalyzeResponse`` is a thin projection of :class:`orchestrator.pipeline.PipelineResult`
for the SYNCHRONOUS ``/research`` action (and any future synchronous run): it reports
*which* artefacts the pass produced (``has_extraction`` / ``has_brief`` / ``has_draft``)
plus the per-stage degradation notes (``errors``).

``AnalyzeStartedResponse`` is what the now-ASYNCHRONOUS re-analyze endpoint returns
(ADR-006): the pipeline is scheduled on a background task, so there are no artefact
booleans yet — only an acknowledgement carrying the conversation id and the new
``analysis_status`` (``"analyzing"``). The UI polls the status endpoint for completion.
"""

from uuid import UUID

from pydantic import BaseModel, Field


class ModelOverrideRequest(BaseModel):
    """Optional ad-hoc model override for a per-conversation action (FR-14).

    Backs the per-action "run with a specific model" dropdown on reanalyze / research.
    Both fields are optional; only when BOTH ``provider`` and ``model`` are present does
    the action run once with that provider/model instead of the configured default. An
    absent body (or a partial one) means "use the default", so existing body-less callers
    keep working unchanged.
    """

    provider: str | None = None
    model: str | None = None


class AnalyzeResponse(BaseModel):
    """Outcome of one SYNCHRONOUS pipeline pass (``/research``, ADR-006).

    The booleans say whether each pipeline stage produced and persisted an
    artefact; ``errors`` carries a human-readable note for every stage that
    degraded (NFR-04: the pass always returns 200, partial success and all). An
    empty ``errors`` list with all three booleans ``True`` is a clean full run.
    """

    conversation_id: UUID
    has_extraction: bool
    has_brief: bool
    has_draft: bool
    errors: list[str] = Field(default_factory=list)


class AnalyzeStartedResponse(BaseModel):
    """Acknowledgement that a background pipeline pass was SCHEDULED (ADR-006).

    Returned by ``POST /conversations/{id}/analyze`` now that the pipeline runs off
    the request: it carries the conversation id and the freshly-persisted
    ``analysis_status`` (``"analyzing"``). The UI shows the "Analyzing…" badge and polls
    ``GET /conversations/{id}/analysis-status`` until it flips to ``"ready"`` / ``"failed"``.
    """

    conversation_id: UUID
    status: str
