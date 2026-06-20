"""Prompt construction for FR-05 structured extraction.

A single well-formed instruction that tells the model to read an arbitrary recruiter
message (LinkedIn-in-HTML, pasted text, signatures and links — any shape) and return
ONLY a JSON object matching :class:`ExtractionPayload`. The hard rules encode NFR-06:
use ``null`` for anything not stated, and **never fabricate**. The agency rule mirrors
FR-05: when the sender recruits "for our client", the client is the ``hiring_company``
and the sender's org is the ``recruiter_company`` with ``is_via_agency = true``.

The optional ``sender`` is prepended as a ``FROM:`` line and named in the company rule
as a last-resort cue: a message from ``@exadel.com`` is from *Exadel* even when the body
never spells it out — which is what stops an agency lead from reading as "Unknown
company". The deterministic backstop (a generic-provider-aware domain → company mapping)
lives in the use-case; the prompt only instructs the model to try the domain too.

Keeping the prompt here (application layer, provider-agnostic) means the
``LLMProvider`` port stays a dumb text-in/text-out seam; JSON parsing, schema
validation, and retry all live in the use-case.

FR-14: ``build_extraction_prompt`` accepts an optional per-action ``override`` template
(the ``extract`` action's configured prompt). When present it replaces the built-in
instruction, with the verbatim message (FROM preamble included) available as
``{message}`` (appended when the template omits it).
"""

from shared.llm.prompt_override import apply_prompt_override

# Allowed enum labels, surfaced in the prompt so the model emits values the
# Pydantic schema will accept (anything else → null).
_SENIORITY = "junior | mid | senior | lead | exec"
_EMPLOYMENT = "perm | contract | b2b | other"
_REMOTE = "onsite | hybrid | remote"
_INTENT = "new_role | follow_up | screening | other"


def _sender_header(sender: str | None) -> str:
    """A ``FROM:`` preamble so the model can use the sender (its domain in particular)
    as a company cue. Empty when the sender is unknown."""
    return f"FROM: {sender}\n\n" if sender else ""


def build_extraction_prompt(
    message_body: str, *, sender: str | None = None, override: str | None = None
) -> str:
    """Build the extraction instruction for a message (+ optional sender).

    The returned string embeds the verbatim message (with a ``FROM:`` preamble when
    available) and asks for a single JSON object with exactly the schema fields. Used by
    ``ExtractOpportunity``; the raw response is parsed with
    ``ExtractionPayload.model_validate_json``.

    When a per-action ``override`` template is configured (FR-14), it replaces the
    built-in instruction; the message (preamble included) is substituted into its
    ``{message}`` token (or appended when the token is absent).
    """
    content = f"{_sender_header(sender)}{message_body}"
    if override is not None:
        return apply_prompt_override(override, {"message": content})
    return f"""You are an information-extraction engine for a job seeker's outreach assistant.
Read the recruiter message below and extract the opportunity into structured fields.
The message may be a LinkedIn note inside an HTML email, pasted text with links and
signatures, or any other unpredictable layout — extract whatever facts are present, and
mine the SIGNATURE / FOOTER (sender name, title, company, links) as hard as the body.

Return ONLY a single JSON object (no prose, no markdown fences) with EXACTLY these keys:

- "hiring_company": string | null   — the real employer / client
- "recruiter_company": string | null — the recruiting agency or sender's organisation
- "is_via_agency": boolean          — true if the sender is recruiting on behalf of a client
- "role_title": string | null
- "recruiter_name": string | null
- "seniority": one of [{_SENIORITY}] | null
- "employment_type": one of [{_EMPLOYMENT}] | null
- "location": string | null
- "remote": one of [{_REMOTE}] | null
- "compensation": string | null     — copied verbatim from the message
- "tech_stack": array of strings    — [] if none mentioned
- "key_points": array of strings    — [] if none worth noting
- "job_url": string | null
- "intent": one of [{_INTENT}] | null
- "summary": string                 — one line, at most 280 characters
- "confidence": object              — per-field name -> number between 0 and 1; {{}} if unsure

HARD RULES (these protect the user's trust):
1. If a fact is NOT stated in the message, set that field to null (or [] / {{}} for
   collections). NEVER guess, infer beyond the text, or fabricate a value.
2. Distinguish the recruiter/agency from the actual hiring company. When the sender
   writes that they are recruiting "for our client" (or similar), set
   is_via_agency = true, put the CLIENT in "hiring_company", and put the sender's
   own organisation in "recruiter_company".
3. COMPANY from any cue: name it from the body, the SIGNATURE / FOOTER (e.g. "Talent
   Partner at Exadel", an "Exadel.com" line, a company link), or — when the company is
   named NOWHERE in the text — the sender's email DOMAIN (a message FROM someone at
   "@exadel.com" is from "Exadel"). Put the sender's own org in "recruiter_company".
   Do NOT derive a company from a generic mail provider (gmail/outlook/...) or a
   job-board / ATS relay (greenhouse/lever/workday/erecruiter/...).
4. "summary" must be a single concise line (<= 280 characters).
5. Output valid JSON only — nothing before or after the object.

MESSAGE:
\"\"\"
{content}
\"\"\"
"""
