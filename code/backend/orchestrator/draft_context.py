"""Assemble the FR-07 :class:`DraftContext` from the upstream artefacts.

A coordination seam (ADR-003): it composes the drafting input from SEVERAL features'
read models — the extraction (FR-05), the research brief (FR-06), and the conversation
itself (its FR-10 stage + the FR-09 verbatim thread). The features never import one
another; only the orchestrator (here) and the composition root know about more than one,
which is why both the per-message pipeline and the user-triggered regenerate flow share
this single builder instead of each hand-rolling the mapping.

The whole point is that a draft is grounded in EVERYTHING we know — the recruiter's name
(so the reply is addressed, never a "[Recruiter Name]" placeholder), the position detail
(so the fit points are specific), and where the conversation actually is (so a thread at
the interview/offer stage gets a confirmation, not a cold opening pitch).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from features.drafting.domain.models import DraftContext, ThreadMessage
from shared.db.enums import Direction

if TYPE_CHECKING:
    from features.extraction.domain.models import Extraction
    from features.research.domain.models import Brief
    from features.tracking.domain.models import Message
    from shared.db.enums import ConversationStage


def build_draft_context(
    *,
    extraction: Extraction | None,
    brief: Brief | None,
    stage: ConversationStage | None,
    messages: list[Message] | None = None,
) -> DraftContext:
    """Compose the stage-aware drafting context (FR-07 / FR-10).

    Pulls the recruiter + position detail from the ``extraction`` (FR-05), the position
    requirements + relevance from the ``brief`` (FR-06), the current ``stage`` (FR-10),
    and the verbatim ``messages`` thread (FR-09). Every field degrades to ``None`` /
    empty when its source is absent, so a thin context still produces a draft. The
    thread is mapped to plain :class:`ThreadMessage` records (``from_candidate`` = an
    outbound reply) so the drafting feature never imports the tracking ``Message``.
    """
    thread = [
        ThreadMessage(from_candidate=m.direction is Direction.outbound, body=m.body)
        for m in (messages or [])
    ]
    return DraftContext(
        hiring_company=extraction.hiring_company if extraction else None,
        role_title=extraction.role_title if extraction else None,
        key_points=list(extraction.key_points) if extraction else [],
        position_requirements=list(brief.position_requirements) if brief else [],
        relevance_notes=brief.relevance_notes if brief else None,
        recruiter_name=extraction.recruiter_name if extraction else None,
        recruiter_company=extraction.recruiter_company if extraction else None,
        is_via_agency=extraction.is_via_agency if extraction else False,
        seniority=extraction.seniority if extraction else None,
        employment_type=extraction.employment_type if extraction else None,
        location=extraction.location if extraction else None,
        compensation=extraction.compensation if extraction else None,
        tech_stack=list(extraction.tech_stack) if extraction else [],
        job_url=extraction.job_url if extraction else None,
        intent=extraction.intent if extraction else None,
        summary=extraction.summary if extraction else None,
        stage=stage,
        thread=thread,
    )
