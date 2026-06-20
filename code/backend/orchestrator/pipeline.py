"""Per-message pipeline orchestrator (ADR-006 / NFR-04).

Wires one pass of the pipeline for a single conversation — **extract → research →
draft** — and persists each stage's result. As of ADR-006 (asynchronous) it runs on
a BACKGROUND task off the ingesting request (driven by
``orchestrator.background.schedule_pipeline``), over that task's own fresh session;
by the time ``run`` is called the conversation + verbatim inbound message are already
persisted by intake, so the orchestrator only adds the AI artefacts on top. The
orchestrator class itself is unchanged by that move — it is pure coordination and is
agnostic to *who* calls ``run`` and *when*.

The whole point of this layer is **graceful degradation** (NFR-04): a downstream
failure must never roll back the captured conversation/message and must never
abort the run. Every stage is therefore guarded —

- **Extract** may raise (provider down, persistently invalid JSON). On failure the
  pipeline records an error and stops the AI chain *without re-raising* — the
  conversation + message survive, nothing is fabricated, and the user can retry or
  fill the fields manually.
- **Research** never raises in production (``BuildBrief`` degrades into
  ``fit_flags``), but it is still wrapped defensively so an unexpected crash drops
  only the brief — drafting still proceeds (NFR-04 #1: "drafting still completes
  when research fails").
- **Draft** needs an active profile and an extraction to ground itself; when either
  is missing the draft is skipped with a recorded reason rather than failing.

Agency rule (FR-05): extraction already normalises ``hiring_company`` to the *real
client* even when the message came via an agency (``is_via_agency=True``). Step 3
researches ``extraction.hiring_company``, so it automatically targets the client,
not the recruiting agency — we deliberately keep it that way.

This module is the coordination seam (ADR-003): it MAY depend on several features
at once. The features never import each other; only the orchestrator (and the
composition root) knows about more than one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

from features.fit.domain.models import FitContext, Flag
from orchestrator.draft_context import build_draft_context

if TYPE_CHECKING:
    from features.drafting.application.use_cases.generate_draft import GenerateDraft
    from features.drafting.domain.models import Draft
    from features.extraction.application.use_cases.extract_opportunity import (
        ExtractOpportunity,
    )
    from features.extraction.domain.models import Extraction
    from features.fit.application.use_cases.compute_flags import ComputeFlags
    from features.profile.application.ports.outbound import (
        GoalsRepository,
        ProfileRepository,
    )
    from features.profile.domain.models import Goals
    from features.research.application.use_cases.build_brief import BuildBrief
    from features.research.domain.models import Brief
    from features.tracking.application.ports.outbound import (
        ConversationRepository,
        MessageRepository,
    )
    from features.tracking.application.use_cases.classify_stage import ClassifyStage
    from features.tracking.domain.models import Message
    from shared.db.enums import ConversationStage


@dataclass(frozen=True, slots=True)
class PipelineResult:
    """Outcome of one pipeline pass for a conversation.

    Each artefact is ``None`` when its stage did not produce one (skipped or
    failed); ``errors`` collects a human-readable note for every stage that
    degraded, so the caller can surface partial success without inspecting logs.
    """

    conversation_id: UUID
    extraction: Extraction | None = None
    brief: Brief | None = None
    draft: Draft | None = None
    # The stage the conversation was advanced to this pass, or ``None`` when stage
    # classification was skipped/degraded or left the stage unchanged (no-op).
    stage: ConversationStage | None = None
    flags: list[Flag] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _goals_summary(goals: Goals | None) -> str | None:
    """Render the owner's goals as a short advisory string for the research prompt.

    Returns ``None`` when there is nothing useful to say, so the research use-case
    treats goals as simply absent rather than empty noise.
    """
    if goals is None:
        return None
    parts: list[str] = []
    if goals.target_roles:
        parts.append("Target roles: " + ", ".join(goals.target_roles))
    if goals.priorities:
        parts.append("Priorities: " + ", ".join(goals.priorities))
    if goals.deal_breakers:
        parts.append("Deal-breakers: " + ", ".join(goals.deal_breakers))
    return "; ".join(parts) if parts else None


class PipelineOrchestrator:
    """Run extract → research → draft for one conversation (ADR-006)."""

    def __init__(
        self,
        messages: MessageRepository,
        profiles: ProfileRepository,
        goals: GoalsRepository,
        extract: ExtractOpportunity,
        build_brief: BuildBrief,
        generate_draft: GenerateDraft,
        compute_flags: ComputeFlags | None = None,
        classify_stage: ClassifyStage | None = None,
        conversations: ConversationRepository | None = None,
    ) -> None:
        self._messages = messages
        self._profiles = profiles
        self._goals = goals
        self._extract = extract
        self._build_brief = build_brief
        self._generate_draft = generate_draft
        # Optional so existing callers (and tests) that omit it keep working;
        # when absent, the pipeline simply produces no flags.
        self._compute_flags = compute_flags
        # Optional for the same reason; when absent the conversation's stage is left
        # untouched (the pre-FR-10-classifier behaviour). The composition root wires it.
        self._classify_stage = classify_stage
        # Optional read-side repo: lets the draft step ground itself in the conversation's
        # current stage (FR-07/FR-10). When absent, drafting falls back to a stageless
        # context (the prior behaviour) — kept optional so existing tests are unaffected.
        self._conversations = conversations

    async def run(self, *, conversation_id: UUID) -> PipelineResult:
        errors: list[str] = []

        # The conversation + inbound message are already persisted by intake.
        msg = await self._messages.latest_for_conversation(conversation_id)
        if msg is None:
            return PipelineResult(
                conversation_id=conversation_id,
                errors=["no message to process"],
            )

        extraction = await self._run_extraction(conversation_id, msg, errors)
        brief = await self._run_research(conversation_id, extraction, errors)
        # Classify the stage BEFORE drafting so the reply matches where the thread is
        # (an imported mid-thread conversation drafts a confirmation, not a cold pitch).
        stage = await self._run_classify_stage(conversation_id, errors)
        draft = await self._run_draft(conversation_id, extraction, brief, errors)
        flags = await self._run_flags(conversation_id, extraction, brief, errors)

        return PipelineResult(
            conversation_id=conversation_id,
            extraction=extraction,
            brief=brief,
            draft=draft,
            stage=stage,
            flags=flags,
            errors=errors,
        )

    async def _run_extraction(
        self, conversation_id: UUID, msg: Message, errors: list[str]
    ) -> Extraction | None:
        """Extract structured data, degrading on any failure (NFR-04).

        ``ExtractOpportunity`` raises ``ValidationError`` on persistently invalid
        JSON and may surface a provider/network error. We catch *everything* and
        return ``None`` so the run still completes and the already-persisted
        conversation + message are never rolled back — no data loss, nothing
        fabricated.
        """
        try:
            return await self._extract.execute(
                conversation_id=conversation_id,
                source_message_id=msg.id,
                message_body=msg.body,
            )
        except Exception as exc:  # noqa: BLE001 — degrade, never abort the run
            errors.append(f"extraction failed: {exc}")
            return None

    async def _run_research(
        self,
        conversation_id: UUID,
        extraction: Extraction | None,
        errors: list[str],
    ) -> Brief | None:
        """Research the company, only when extraction yielded one.

        Agency rule (FR-05): ``hiring_company`` is already the *client* even when
        the message came via an agency, so researching it automatically targets the
        client, not the recruiting agency. We fall back to ``recruiter_company``
        only when there is no client at all. ``BuildBrief`` never raises in
        production, but we still wrap it so an unexpected crash drops only the brief
        and drafting can still proceed (NFR-04 #1).
        """
        if extraction is None:
            return None

        company = extraction.hiring_company or extraction.recruiter_company
        if not company:
            errors.append("no company to research")
            return None

        profile_text = await self._profiles.get_grounding_text()
        goals = await self._goals.get()
        try:
            return await self._build_brief.execute(
                conversation_id=conversation_id,
                researched_company=company,
                job_url=extraction.job_url,
                profile_text=profile_text or None,
                goals_summary=_goals_summary(goals),
            )
        except Exception as exc:  # noqa: BLE001 — research must never block drafting
            errors.append(f"research failed: {exc}")
            return None

    async def _run_draft(
        self,
        conversation_id: UUID,
        extraction: Extraction | None,
        brief: Brief | None,
        errors: list[str],
    ) -> Draft | None:
        """Generate the tailored reply when grounding documents + extraction exist.

        Drafting needs the candidate's experience (the active grounding documents —
        CV, cover letter, others, RW-3) and the extracted opportunity to ground its
        fit points; the brief is optional, so a draft is still produced when research
        degraded or was skipped (NFR-04 #1). Any failure is recorded and swallowed —
        the conversation is retained.
        """
        profile_text = await self._profiles.get_grounding_text()
        if not profile_text:
            errors.append("no active profile; draft skipped")
            return None
        if extraction is None:
            errors.append("no extraction; draft skipped")
            return None

        # Stage-aware grounding (FR-07/FR-10): the recruiter name + position detail
        # (extraction), the verbatim thread (messages) and the current stage — which the
        # classify step just advanced on this same session — so the reply matches where
        # the conversation is, addressed by name.
        messages = await self._messages.list_by_conversation(conversation_id)
        stage = None
        if self._conversations is not None:
            conversation = await self._conversations.get(conversation_id)
            stage = conversation.stage if conversation else None
        context = build_draft_context(
            extraction=extraction, brief=brief, stage=stage, messages=messages
        )
        try:
            return await self._generate_draft.execute(
                conversation_id=conversation_id,
                profile_text=profile_text,
                context=context,
            )
        except Exception as exc:  # noqa: BLE001 — degrade, never abort the run
            errors.append(f"draft failed: {exc}")
            return None

    async def _run_flags(
        self,
        conversation_id: UUID,
        extraction: Extraction | None,
        brief: Brief | None,
        errors: list[str],
    ) -> list[Flag]:
        """Compute the advisory FR-08 flags, once extraction succeeded.

        Flags are purely informational (FR-08), so this stage is wired only when a
        ``ComputeFlags`` use-case was injected and is wrapped defensively: any
        failure is recorded and swallowed (NFR-04) — the conversation, extraction,
        brief and draft are all retained and the flag list simply stays empty.
        """
        if self._compute_flags is None or extraction is None:
            return []

        goals = await self._goals.get()
        profile_text = await self._profiles.get_grounding_text()
        context = self._build_fit_context(extraction, brief, goals, profile_text)
        try:
            return await self._compute_flags.execute(
                conversation_id=conversation_id,
                context=context,
            )
        except Exception as exc:  # noqa: BLE001 — flags are advisory; never abort
            errors.append(f"flag computation failed: {exc}")
            return []

    async def _run_classify_stage(
        self, conversation_id: UUID, errors: list[str]
    ) -> ConversationStage | None:
        """Read the thread and advance the conversation's stage (FR-10), when wired.

        Optional like flags: when no ``ClassifyStage`` was injected the step is skipped.
        It runs last and is advisory to the *run* — a failure is recorded and swallowed
        (NFR-04) so the extraction/brief/draft already persisted are retained. Returns the
        stage advanced to, or ``None`` (skipped, degraded, or already at that stage).
        """
        if self._classify_stage is None:
            return None
        try:
            return await self._classify_stage.execute(conversation_id=conversation_id)
        except Exception as exc:  # noqa: BLE001 — advisory; never abort the run
            errors.append(f"stage classification failed: {exc}")
            return None

    @staticmethod
    def _build_fit_context(
        extraction: Extraction,
        brief: Brief | None,
        goals: Goals | None,
        profile_text: str | None,
    ) -> FitContext:
        """Assemble the read-only :class:`FitContext` the FR-08 rules consume.

        Goals supply the target/avoid roles and the strategic-exception policy;
        the extraction supplies the role title, per-field confidence, and the
        client/recruiter employer pair; the brief supplies the position
        requirements; the combined active grounding documents (RW-3) supply the
        candidate text for gap detection.
        """
        return FitContext(
            target_roles=list(goals.target_roles) if goals else [],
            avoid_roles=list(goals.avoid_roles) if goals else [],
            allow_strategic_exceptions=(
                goals.allow_strategic_exceptions if goals else True
            ),
            role_title=extraction.role_title,
            position_requirements=(
                list(brief.position_requirements) if brief else []
            ),
            profile_text=profile_text or None,
            field_confidence=dict(extraction.confidence),
            is_via_agency=extraction.is_via_agency,
            hiring_company=extraction.hiring_company,
            recruiter_company=extraction.recruiter_company,
        )
