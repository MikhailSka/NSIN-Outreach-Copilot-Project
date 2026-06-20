"""Prompt construction for FR-06 company + position research.

A single well-formed instruction that tells the model to synthesize a two-part
brief — company *and* role — grounded **only** in the supplied web sources and
job page, and to return ONLY a JSON object matching :class:`BriefPayload`. The
hard rules encode FR-06: cite nothing that the sources cannot support (uncited
claims are omitted), map the role's requirements to the user's profile and goals
as ``relevance_notes`` using profile-backed evidence only, and turn unmatched
requirements into ``fit_flags`` rather than invented strengths.

Keeping the prompt here (application layer, provider-agnostic) means the
``LLMProvider`` port stays a dumb text-in/text-out seam; JSON parsing, schema
validation, retry, and degradation all live in the ``BuildBrief`` use-case.

FR-14: ``build_research_prompt`` accepts an optional per-action ``override`` template
(the ``research`` action's configured prompt). When present it replaces the built-in
instruction; the company (``{company}``), web sources (``{sources}``), position page
(``{job_page}``), profile (``{profile}``) and goals (``{goals}``) are available as
placeholders — each appended when its token is absent, so an override can never drop the
sources the brief must be grounded in.
"""

from shared.llm.prompt_override import apply_prompt_override


def build_research_prompt(
    *,
    company: str,
    sources_text: str,
    job_page: str | None,
    profile_text: str | None,
    goals_summary: str | None,
    override: str | None = None,
) -> str:
    """Build the research instruction for ``company``.

    ``sources_text`` is the concatenated title/url/snippet of the web hits (plus
    the fetched job page, when present). ``job_page`` is the raw position text, if
    a job link was reachable. ``profile_text`` / ``goals_summary`` ground the
    relevance mapping. The raw response is parsed with
    ``BriefPayload.model_validate_json``.

    When a per-action ``override`` template is configured (FR-14), it replaces the
    built-in instruction; the company / sources / position page / profile / goals are
    substituted into their tokens (or appended when absent).
    """
    if override is not None:
        return apply_prompt_override(
            override,
            {
                "company": company,
                "sources": sources_text,
                "job_page": job_page or "(none supplied)",
                "profile": profile_text or "(none supplied)",
                "goals": goals_summary or "(none supplied)",
            },
        )

    job_section = (
        f'\nPOSITION PAGE (the job description to summarize):\n"""\n{job_page}\n"""\n'
        if job_page
        else "\nPOSITION PAGE: (none supplied — leave the position_* fields empty)\n"
    )
    profile_section = (
        f'\nUSER PROFILE (for relevance mapping):\n"""\n{profile_text}\n"""\n'
        if profile_text
        else "\nUSER PROFILE: (none supplied)\n"
    )
    goals_section = (
        f'\nUSER GOALS:\n"""\n{goals_summary}\n"""\n'
        if goals_summary
        else "\nUSER GOALS: (none supplied)\n"
    )

    return f"""You are a research assistant for a job seeker's outreach copilot.
Produce a concise two-part brief about the REAL hiring company "{company}" and,
if a position page is supplied, the specific role — using ONLY the web sources
and position page provided below. Do not use outside knowledge.

Return ONLY a single JSON object (no prose, no markdown fences) with EXACTLY
these keys:

- "company_summary": string | null   — what the company does, at most ~8 lines
- "company_size": string | null      — rough size / headcount if stated
- "news": array of strings           — recent notable, dated items; [] if none
- "position_requirements": array of strings    — key requirements from the JD; []
- "position_responsibilities": array of strings — key responsibilities; []
- "relevance_notes": string | null   — how the role maps to the user's profile/goals
- "fit_flags": array of strings      — gaps / mismatches / caveats; [] if none

HARD RULES (these protect the user's trust):
1. Ground EVERY statement in the supplied sources or position page. If the
   sources do not support a claim, omit it — set the field to null (or [] for
   lists). NEVER guess, infer beyond the provided text, or fabricate a value.
2. "{company}" is the company to research. If the sources are about a different
   organisation, do not invent details about "{company}"; leave fields empty.
3. For "relevance_notes", map the position's requirements to PROFILE-BACKED
   evidence only — concrete experience present in the user profile/goals.
   Requirements the profile does NOT support must become entries in "fit_flags"
   (e.g. "no Kubernetes experience"), never invented strengths.
4. Keep "company_summary" to at most ~8 lines.
5. Output valid JSON only — nothing before or after the object.
{job_section}{profile_section}{goals_section}
WEB SOURCES:
\"\"\"
{sources_text}
\"\"\"
"""
