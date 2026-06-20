"""RunResearch — on-demand company research for one conversation (FR-06 / ADR-014).

The staged Gmail import deliberately runs **extraction only** (job / status / info
from the email); **company research is a separate, user-initiated action** clicked
after a conversation is consolidated. This use-case is that action: it reads the
conversation's existing extraction (the company to research), grounds the prompt with
the owner's profile + goals, and runs :class:`BuildBrief` — without re-extracting or
drafting. It lives in the orchestrator layer because it coordinates several features
(extraction, profile, research), like the pipeline.
"""

from uuid import UUID

from features.extraction.application.ports.outbound import ExtractionRepository
from features.profile.application.ports.outbound import (
    GoalsRepository,
    ProfileRepository,
)
from features.research.application.use_cases.build_brief import BuildBrief
from features.research.domain.models import Brief
from orchestrator.pipeline import _goals_summary
from shared.errors import ValidationError


class RunResearch:
    """Run company research for a conversation on demand (separate from import)."""

    def __init__(
        self,
        extractions: ExtractionRepository,
        profiles: ProfileRepository,
        goals: GoalsRepository,
        build_brief: BuildBrief,
    ) -> None:
        self._extractions = extractions
        self._profiles = profiles
        self._goals = goals
        self._build_brief = build_brief

    async def execute(self, *, conversation_id: UUID) -> Brief:
        extraction = await self._extractions.get_by_conversation(conversation_id)
        if extraction is None:
            raise ValidationError(
                "Analyze the conversation first, then research the company."
            )
        # FR-05 agency rule: hiring_company is already the client even via an agency.
        company = extraction.hiring_company or extraction.recruiter_company
        if not company:
            raise ValidationError("No company was found to research yet.")
        profile_text = await self._profiles.get_grounding_text()
        goals = await self._goals.get()
        return await self._build_brief.execute(
            conversation_id=conversation_id,
            researched_company=company,
            job_url=extraction.job_url,
            profile_text=profile_text or None,
            goals_summary=_goals_summary(goals),
        )
