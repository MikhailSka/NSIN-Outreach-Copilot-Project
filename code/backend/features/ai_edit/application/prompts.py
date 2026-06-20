"""Prompt construction for the FR-19 ai_edit action (instruction → structured patch).

A single well-formed instruction that gives the model: the user's plain-language
instruction, optional pasted context, the CURRENT editable state of the conversation
(brief fields, notes, scalar fields, recent thread), and the owner's profile/goals as
grounding — and asks it to return ONLY a JSON object matching :class:`AiEditPayload`:
either a list of structured ops over the ALLOWED targets, or a refusal.

The prompt is where the NFR-06 guardrail is *stated* (refuse out-of-scope / off-limits
/ ungrounded; never fabricate); the application-layer schema then *enforces* it, so a
model that ignores the instruction still cannot produce an applied off-limits change.

Keeping the prompt here (application layer, provider-agnostic) keeps the
``LLMProvider`` port a dumb text-in/text-out seam — JSON parsing, schema validation,
retry, and the safe-refusal fallback all live in ``ProposeAiEdit``.

FR-14: ``build_ai_edit_prompt`` accepts an optional per-action ``override`` template
(the ``ai_edit`` action's configured prompt). When present it replaces the built-in
instruction, with the user instruction (``{instruction}``), the pasted context
(``{context}``), and the current editable conversation state (``{state}``) available as
placeholders — each appended automatically when its token is absent, so an override can
never drop the instruction or the grounding the structured patch must be built from.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from features.ai_edit.domain.models import (
    EDITABLE_BRIEF_FIELDS,
    WHITELISTED_FIELDS,
)
from shared.llm.prompt_override import apply_prompt_override


@dataclass(frozen=True, slots=True)
class EditGrounding:
    """The read-only grounding the prompt is built from (assembled by the use-case).

    Every field is the CURRENT persisted value so the model proposes a real before→
    after. Lists/None are tolerated; the builder renders placeholders. ``profile_text``
    and ``goals_summary`` are the same grounding sources drafting/research use (FR-01),
    included so the model can judge whether a fit claim is supported — and refuse to
    invent one that is not.
    """

    # Conversation scalar state (the whitelisted fields, FR-19 §4).
    role_title: str | None = None
    status: str | None = None
    stage: str | None = None
    next_action: str | None = None
    notes: str | None = None
    recruiter_company: str | None = None
    hiring_company: str | None = None
    # Recent verbatim thread, oldest→newest, already rendered as "DIRECTION: body".
    thread: list[str] = field(default_factory=list)
    # Current research brief fields (FR-06), when a brief exists.
    has_brief: bool = False
    company_summary: str | None = None
    company_size: str | None = None
    relevance_notes: str | None = None
    news: list[str] = field(default_factory=list)
    position_requirements: list[str] = field(default_factory=list)
    position_responsibilities: list[str] = field(default_factory=list)
    # Owner grounding (FR-01) — never editable here, only context.
    profile_text: str | None = None
    goals_summary: str | None = None


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "(none)"


def _line(label: str, value: str | None) -> str:
    return f"- {label}: {value if value else '(empty)'}"


def _brief_section(g: EditGrounding) -> str:
    if not g.has_brief:
        return "RESEARCH BRIEF: (none yet — a 'brief' edit is not possible)\n"
    return (
        "RESEARCH BRIEF (FR-06) — editable fields:\n"
        f"{_line('company_summary', g.company_summary)}\n"
        f"{_line('company_size', g.company_size)}\n"
        f"{_line('relevance_notes', g.relevance_notes)}\n"
        f"- news:\n{_bullets(g.news)}\n"
        f"- position_requirements:\n{_bullets(g.position_requirements)}\n"
        f"- position_responsibilities:\n{_bullets(g.position_responsibilities)}\n"
    )


def _state_block(grounding: EditGrounding) -> str:
    """Render the CURRENT editable conversation state (the only editable grounding).

    Shared by the built-in prompt and the FR-14 override path, so an overridden
    ``ai_edit`` prompt still receives the same before→after grounding (as ``{state}``)
    and cannot fabricate against missing data.
    """
    thread_text = "\n".join(grounding.thread) if grounding.thread else "(no messages yet)"
    profile_text = grounding.profile_text or "(no profile uploaded)"
    goals_text = grounding.goals_summary or "(no goals set)"
    return f"""CURRENT CONVERSATION STATE (the only thing you may edit):
{_line('role_title', grounding.role_title)}
{_line('status', grounding.status)}
{_line('stage', grounding.stage)}
{_line('next_action', grounding.next_action)}
{_line('notes', grounding.notes)}
{_line('recruiter_company', grounding.recruiter_company)}
{_line('hiring_company (read-only context)', grounding.hiring_company)}

{_brief_section(grounding)}RECENT THREAD (verbatim, oldest→newest):
\"\"\"
{thread_text}
\"\"\"

OWNER PROFILE (grounding only — NEVER editable here):
\"\"\"
{profile_text}
\"\"\"

OWNER GOALS (grounding only — NEVER editable here): {goals_text}
"""


def build_ai_edit_prompt(
    *,
    instruction: str,
    context: str | None,
    grounding: EditGrounding,
    override: str | None = None,
) -> str:
    """Build the ai_edit instruction for one conversation (FR-19).

    ``instruction`` is the user's plain-language request; ``context`` is optional
    pasted grounding (a job link, a recruiter snippet) — empty/garbled is treated as
    none. ``grounding`` carries the conversation's current editable state plus the
    owner's profile/goals. The raw response is parsed with
    ``AiEditPayload.model_validate_json``.

    When a per-action ``override`` template is configured (FR-14), it replaces the
    built-in instruction; the user instruction (``{instruction}``), pasted context
    (``{context}``), and the rendered current state (``{state}``) are substituted into
    their tokens (or appended when a token is absent), so the override keeps the
    grounding the patch must be built from.
    """
    context_text = context.strip() if context and context.strip() else "(none)"
    if override is not None:
        return apply_prompt_override(
            override,
            {
                "instruction": instruction,
                "context": context_text,
                "state": _state_block(grounding),
            },
        )

    pasted = (
        f'PASTED CONTEXT (extra grounding the user provided):\n"""\n{context.strip()}\n"""\n'
        if context and context.strip()
        else "PASTED CONTEXT: (none)\n"
    )
    thread_text = "\n".join(grounding.thread) if grounding.thread else "(no messages yet)"
    profile_text = grounding.profile_text or "(no profile uploaded)"
    goals_text = grounding.goals_summary or "(no goals set)"

    return f"""You are an editing assistant for a job seeker's outreach tracker. The user
wants to change something on ONE existing conversation using the instruction below.
Return a STRUCTURED PATCH describing exactly what would change — you do NOT apply
anything; the user previews and confirms it.

USER INSTRUCTION:
\"\"\"
{instruction}
\"\"\"

{pasted}
You may ONLY propose changes to these targets on THIS conversation:
1. target "brief"   — a research-brief field. field MUST be one of: {sorted(EDITABLE_BRIEF_FIELDS)}.
2. target "note"    — the conversation's free-text notes (rewrite/append text).
3. target "message" — APPEND a new message to the thread, stored verbatim (op "append").
4. target "field"   — a single scalar. field MUST be one of: {sorted(WHITELISTED_FIELDS)}.
                      status ∈ open|snoozed|closed; stage ∈ new|researching|replied|
                      in_conversation|interview|offer|closed.

Return ONLY a single JSON object (no prose, no markdown fences) with EXACTLY these keys:

- "grounded": boolean — true if you can make a supported, in-scope change; false to refuse.
- "refusal_reason": string or null — a short reason when grounded is false; null otherwise.
- "ops": array — the proposed changes when grounded is true (empty array when refusing).
    Each op is an object with EXACTLY:
      "target": one of "brief" | "note" | "message" | "field"
      "op":     "set" for brief/note/field, "append" for message
      "field":  the field name for "brief"/"field"; null for "note"/"message"
      "before": the CURRENT value (string; "" for a brand-new message)
      "after":  the proposed new value / the new message body

HARD RULES (these keep the assistant trustworthy — they are graded):
1. REFUSE (grounded=false, give a reason, ops=[]) when the instruction is out of scope,
   cannot be answered from the data below, or targets anything NOT in the four targets
   above. Off-limits examples to ALWAYS refuse: editing the user's profile/CV or goals,
   personal data you don't have (a recruiter's home address, phone), ids, timestamps,
   or invented experience.
2. NEVER fabricate. Do not invent skills, employers, dates, numbers, or facts. If a
   requested fit point is not supported by the PROFILE below, refuse rather than
   inventing it. Adding a message stores it verbatim — do not summarize away content.
3. Only change what the instruction asks for. Set "before" to the real current value
   shown below so the user sees an accurate diff.
4. Output valid JSON only — nothing before or after the object.

CURRENT CONVERSATION STATE (the only thing you may edit):
{_line('role_title', grounding.role_title)}
{_line('status', grounding.status)}
{_line('stage', grounding.stage)}
{_line('next_action', grounding.next_action)}
{_line('notes', grounding.notes)}
{_line('recruiter_company', grounding.recruiter_company)}
{_line('hiring_company (read-only context)', grounding.hiring_company)}

{_brief_section(grounding)}
RECENT THREAD (verbatim, oldest→newest):
\"\"\"
{thread_text}
\"\"\"

OWNER PROFILE (grounding only — NEVER editable here):
\"\"\"
{profile_text}
\"\"\"

OWNER GOALS (grounding only — NEVER editable here): {goals_text}
"""
