"""Prompt construction for the FR-04 relevance gate (recruitment vs noise).

A single well-formed instruction that tells the model to read an arbitrary inbox
message — with its sender + subject as signals — and answer one question: *is this about
a SPECIFIC job the seeker is involved with?* — returning ONLY a JSON object matching
:class:`ClassificationPayload`. It classifies recruitment vs {job_alert, survey, invoice,
marketplace, newsletter, sales, personal, other}; it does NOT judge role fit (that is
FR-08).

The gate judges by CONTENT, not by whether the mail is automated: an ATS application /
interview update (Greenhouse, Lever, eRecruiter, TechTree, …) is recruitment even though
it is a no-reply notification, while a product ad or a non-job class registration is not,
even from a tech company. This keeps the active application thread (interview scheduling,
offers, status updates) while still rejecting ads / newsletters / non-job transactional.

Keeping the prompt here (application layer, provider-agnostic) means the
``LLMProvider`` port stays a dumb text-in/text-out seam; JSON parsing, schema
validation, retry, and the include-when-uncertain fallback all live in the use-case.

FR-14: ``build_classification_prompt`` accepts an optional per-action ``override``
template (the ``filter`` action's configured prompt). When present it is used instead
of the built-in instruction, with the verbatim message (FROM/SUBJECT preamble included)
available as the ``{message}`` placeholder — appended automatically if the template
omits it, so an override can never drop the content it must classify.
"""

from shared.llm.prompt_override import apply_prompt_override

# The classification buckets, surfaced in the prompt so the model emits a label the
# Pydantic schema will accept (anything else → retry). Only ``recruitment`` enters the
# pipeline; ``other`` is the genuinely-ambiguous bucket (the only one the recall valve
# rescues when low-confidence). The rest are specific noise buckets, always excluded.
_CATEGORIES = (
    "recruitment | job_alert | survey | invoice | marketplace | newsletter | "
    "sales | personal | other"
)


def _context_header(sender: str | None, subject: str | None) -> str:
    """A short FROM/SUBJECT preamble so the gate can use the sender + subject as
    signals (a marketing sender or a promo subject is evidence of an ad; an ATS sender
    with an interview subject is evidence of an application thread), not just the
    body. Empty when neither is known."""
    lines: list[str] = []
    if sender:
        lines.append(f"FROM: {sender}")
    if subject:
        lines.append(f"SUBJECT: {subject}")
    return ("\n".join(lines) + "\n\n") if lines else ""


def build_classification_prompt(
    message_body: str,
    *,
    sender: str | None = None,
    subject: str | None = None,
    override: str | None = None,
) -> str:
    """Build the relevance-gate instruction for a message (+ optional sender/subject).

    The returned string embeds the verbatim message (with a FROM/SUBJECT preamble when
    available) and asks for a single JSON object with exactly ``is_recruitment`` /
    ``category`` / ``confidence``. Used by ``ClassifyRelevance``; the raw response is
    parsed with ``ClassificationPayload.model_validate_json``.

    When a per-action ``override`` template is configured (FR-14), it replaces the
    built-in instruction; the message (preamble included) is substituted into its
    ``{message}`` token (or appended when the token is absent).
    """
    content = f"{_context_header(sender, subject)}{message_body}"
    if override is not None:
        return apply_prompt_override(override, {"message": content})
    return f"""You are a relevance gate for a job seeker's inbox.
Decide ONE thing about the message below: is it about a SPECIFIC job the seeker is
involved with — i.e. genuine recruitment? Use the FROM address and SUBJECT as signals,
but judge by the CONTENT.

RECRUITMENT (is_recruitment=true) — KEEP these, INCLUDING automated / no-reply / ATS
senders:
- A recruiter or hiring team writing about a specific role or opportunity.
- The seeker's own ACTIVE APPLICATION THREAD: an interview invitation / scheduling /
  confirmation ("available slots for your interview", "interview confirmation",
  "zaproszenie na rozmowę"), a screening-call invite, an assessment / test invite, an
  "application received" / "under review" / status update from an ATS (Greenhouse,
  Lever, Workday, eRecruiter, TechTree, Embark, …), an OFFER, or a recruiter follow-up.
  These ARE recruitment EVEN when sent from a no-reply / notification / ATS address.

NOT recruitment (is_recruitment=false) — be confident, this is the inbox noise:
- PRODUCT ADS / PROMOTIONS / DEALS / shopping ("today's deals", "-20%", "Meet …") -> "sales".
- NEWSLETTERS / DIGESTS / marketing blasts / community updates -> "newsletter".
- MARKETPLACE listings -> "marketplace".
- JOB-ALERT / talent-community DIGESTS — a list of MANY roles the seeker did NOT apply
  to, "manage your job alerts" -> "job_alert".
- FEEDBACK / SATISFACTION SURVEYS -> "survey".  INVOICES / billing -> "invoice".
- NON-JOB transactional / notifications: order / shipping / receipts, account / security
  / login alerts, a webinar / course / CLASS registration that is NOT a job interview
  (e.g. "you registered for the Cloud Architect Class"), and generic meeting-tool /
  calendar notifications unrelated to a specific job -> "other".
- PERSONAL mail -> "personal".

KEY DISTINCTION: "automated" or "no-reply" does NOT mean "not recruitment" — an ATS
application / interview update IS recruitment; a marketing blast is not. And being
"from a tech company" or carrying a "Zoom / calendar link" does NOT turn a product ad or
a class registration into a job. Decide by whether it concerns a SPECIFIC job the seeker
applied to or was contacted about.

Return ONLY a single JSON object (no prose, no markdown fences) with EXACTLY these keys:
- "is_recruitment": boolean — true for a real role/opportunity or the seeker's active
    application / interview thread (incl. ATS notifications); false for ads, newsletters,
    job-alert digests, surveys, and non-job transactional mail.
- "category": one of [{_CATEGORIES}] — "recruitment" when is_recruitment is true;
    otherwise the best-fitting noise bucket above ("other" only when truly unsure).
- "confidence": number between 0 and 1 — how sure you are of this verdict.

HARD RULES:
1. Output valid JSON only — nothing before or after the object.
2. Be CONFIDENT filtering obvious ads / promotions / newsletters / non-job transactional;
   KEEP an active application or interview thread as recruitment even when it is
   automated. Give LOW confidence only when you genuinely cannot tell.
3. A product ad, a class/webinar registration, or a job-board digest is NOT recruitment,
   even if it mentions roles or comes from a tech company.
4. "category" MUST be exactly one of the listed labels.

MESSAGE:
\"\"\"
{content}
\"\"\"
"""
