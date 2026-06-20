"""BuildBrief use case (FR-06 / NFR-04).

Drives one automatic research run for a conversation and persists the brief. The
flow encodes the FR-06 and NFR-04 rules — research must NEVER block the pipeline,
so every external call (web search, job-page fetch, LLM) is guarded and failures
degrade into ``fit_flags`` instead of exceptions:

- **Web search** grounds the company part. If it fails, the run continues with
  no sources and a ``"limited research"`` flag.
- **Job page.** When a ``job_url`` is supplied it is fetched; an unreachable link
  (raise *or* ``None``) drops the position part and flags
  ``"position link unreachable"``. ``position_source_url`` is only set when the
  page was actually retrieved.
- **LLM synthesis** is schema-validated with :class:`BriefPayload` and exactly
  one retry. If both attempts fail, a minimal brief is still produced from an
  empty payload plus a ``"limited research"`` flag — nothing is ever raised.

``sources`` come from the real web hits (citation/trust), not the model.
Depends only on the ``LLMProvider``, ``WebResearchPort`` and
``ResearchBriefRepository`` ports (no SQLAlchemy, no FastAPI), so it is
unit-tested against ``FakeLLM`` + ``FakeWebResearch`` + the in-memory repository.
"""

from datetime import UTC, datetime
from uuid import UUID

import pydantic

from features.research.application.ports.outbound import (
    ResearchBriefRepository,
    WebResearchPort,
)
from features.research.application.prompts import build_research_prompt
from features.research.application.schema import BriefPayload
from features.research.domain.models import Brief, Source, WebSource
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType
from shared.llm.json_extract import extract_json_text
from shared.llm.port import LLMProvider

# FR-06: the LLM output is schema-validated with exactly one automatic retry.
_MAX_ATTEMPTS = 2

# Degradation flags (FR-06 error scenarios / NFR-04).
_LIMITED_RESEARCH = "limited research"
_POSITION_UNREACHABLE = "position link unreachable"

# How much of a fetched job page to feed the model (keep the prompt bounded).
_JOB_PAGE_PROMPT_LIMIT = 4000


def _dedupe(flags: list[str]) -> list[str]:
    """Return ``flags`` with duplicates removed, preserving first-seen order."""
    seen: set[str] = set()
    result: list[str] = []
    for flag in flags:
        if flag not in seen:
            seen.add(flag)
            result.append(flag)
    return result


def _sources_text(sources: list[WebSource], job_page: str | None) -> str:
    """Render the web hits (and the job page) as grounding text for the prompt."""
    blocks: list[str] = []
    for src in sources:
        blocks.append(f"- {src.title} ({src.url})\n  {src.snippet}".rstrip())
    if job_page:
        blocks.append(f"- [Job page]\n  {job_page[:_JOB_PAGE_PROMPT_LIMIT]}")
    return "\n".join(blocks) if blocks else "(no sources available)"


class BuildBrief:
    """Research a company + position and persist the brief (FR-06)."""

    def __init__(
        self,
        llm: LLMProvider,
        web: WebResearchPort,
        briefs: ResearchBriefRepository,
        *,
        prompt_override: str | None = None,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._llm = llm
        self._web = web
        self._briefs = briefs
        # FR-14: the per-action (``research``) prompt-override template, or None → the
        # built-in research prompt. Resolved + injected by the composition root.
        self._prompt_override = prompt_override
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        conversation_id: UUID,
        researched_company: str,
        job_url: str | None = None,
        profile_text: str | None = None,
        goals_summary: str | None = None,
    ) -> Brief:
        fit_flags: list[str] = []

        # --- Company part: free web search (never blocks the pipeline) --------
        sources: list[WebSource] = []
        try:
            sources = await self._web.search(researched_company)
        except Exception:
            fit_flags.append(_LIMITED_RESEARCH)

        # --- Position part: fetch the job link if one was supplied ------------
        job_page: str | None = None
        if job_url:
            try:
                job_page = await self._web.fetch(job_url)
            except Exception:
                job_page = None
            if job_page is None:
                fit_flags.append(_POSITION_UNREACHABLE)

        # --- LLM synthesis: schema-validated with one retry -------------------
        payload = await self._synthesize(
            company=researched_company,
            sources_text=_sources_text(sources, job_page),
            job_page=job_page,
            profile_text=profile_text,
            goals_summary=goals_summary,
            fit_flags=fit_flags,
        )

        brief = Brief(
            conversation_id=conversation_id,
            researched_company=researched_company,
            company_summary=payload.company_summary,
            company_size=payload.company_size,
            news=list(payload.news),
            sources=[Source(title=s.title, url=s.url) for s in sources],
            position_source_url=job_url if job_page else None,
            position_requirements=list(payload.position_requirements),
            position_responsibilities=list(payload.position_responsibilities),
            relevance_notes=payload.relevance_notes,
            # Model-suggested flags first, then our degradation flags; order-stable
            # and de-duplicated so a flag never appears twice.
            fit_flags=_dedupe(list(payload.fit_flags) + fit_flags),
        )
        saved = await self._briefs.upsert(brief)
        # Record the AI ``research`` action once the brief is persisted (the moment is
        # the event date — no source date for the research itself). Best-effort: a
        # recorder failure must not fail research (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.research,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )
        return saved

    async def _synthesize(
        self,
        *,
        company: str,
        sources_text: str,
        job_page: str | None,
        profile_text: str | None,
        goals_summary: str | None,
        fit_flags: list[str],
    ) -> BriefPayload:
        """Generate and schema-validate the brief, retrying once on bad JSON.

        Unlike extraction (which raises and persists nothing), research must
        always yield *something*: after the final failed attempt this returns an
        empty :class:`BriefPayload` and appends ``"limited research"`` to
        ``fit_flags`` (mutating the caller's list), so a minimal brief is still
        produced and stored. Web/LLM exceptions are never propagated.
        """
        prompt = build_research_prompt(
            company=company,
            sources_text=sources_text,
            job_page=job_page,
            profile_text=profile_text,
            goals_summary=goals_summary,
            override=self._prompt_override,
        )
        for attempt in range(_MAX_ATTEMPTS):
            try:
                raw = await self._llm.generate(prompt)
            except Exception:
                # Treat a provider error like an unusable response: retry, then
                # fall back to a minimal brief.
                if attempt == _MAX_ATTEMPTS - 1:
                    fit_flags.append(_LIMITED_RESEARCH)
                    return BriefPayload()
                continue
            try:
                return BriefPayload.model_validate_json(extract_json_text(raw))
            except (pydantic.ValidationError, ValueError):
                # ``model_validate_json`` raises ValidationError for both
                # malformed JSON and schema violations; retry once, then degrade.
                if attempt == _MAX_ATTEMPTS - 1:
                    fit_flags.append(_LIMITED_RESEARCH)
                    return BriefPayload()
        # Unreachable: the loop either returns above or exhausts the attempts.
        fit_flags.append(_LIMITED_RESEARCH)
        return BriefPayload()
