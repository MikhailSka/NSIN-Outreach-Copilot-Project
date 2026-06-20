"""Prompt construction for FR-07 tailored reply drafting.

A single well-formed instruction that tells the model to write a short, tailored
reply to a recruiter — grounded **only** in the user's profile text and the role's
context — and to return ONLY a JSON object matching :class:`DraftPayload`. The
hard rules encode the FR-07 content spec: a brief acknowledgement, 2-3 fit points
that MUST be supported by both the profile and the role's requirements (omit any
that cannot be grounded — never fabricate), only essential clarifying questions, a
clear next step, and a sign-off — while explicitly excluding a restatement of the
job description and a CV-style info-dump.

Keeping the prompt here (application layer, provider-agnostic) means the
``LLMProvider`` port stays a dumb text-in/text-out seam; JSON parsing, schema
validation, retry, and persistence all live in the ``GenerateDraft`` use-case.

FR-14: ``build_draft_prompt`` accepts an optional per-action ``override`` template
(the ``draft`` action's configured prompt). When present it replaces the built-in
instruction; the candidate profile (``{profile}``), role (``{role}``), company
(``{company}``), role requirements (``{requirements}``), key points (``{key_points}``),
relevance notes (``{relevance}``), tone (``{tone}``) and length target (``{length}``)
are available as placeholders — each appended when its token is absent, so an override
can never drop the profile the fit points must be grounded in.
"""

from features.drafting.domain.models import DraftContext, ThreadMessage
from shared.db.enums import ConversationStage, DraftTone
from shared.llm.prompt_override import apply_prompt_override

# Human-readable guidance per tone, kept beside the enum so the prompt explains
# the requested register rather than leaking a raw enum value to the model.
_TONE_GUIDANCE: dict[DraftTone, str] = {
    DraftTone.warm_professional: (
        "warm and professional — friendly and approachable, but still businesslike"
    ),
    DraftTone.formal: "formal and polished — courteous, measured, no slang or contractions",
    DraftTone.casual: "casual and conversational — relaxed and personable, still respectful",
}


def _bullets(items: list[str]) -> str:
    """Render a list as dash bullets, or a placeholder when empty."""
    return "\n".join(f"- {item}" for item in items) if items else "(none provided)"


# Per-message body cap in the rendered thread — bound the prompt while still giving
# the model the gist of each prior message; only the most recent ones carry signal.
_THREAD_BODY_CAP = 600
_THREAD_MAX_MESSAGES = 8


def _role_facts(context: DraftContext) -> str:
    """Render the known role/recruiter facts as labelled lines (blanks omitted)."""
    lines: list[str] = [f"- Company (the employer): {context.hiring_company or 'unknown'}"]
    if context.is_via_agency and context.recruiter_company:
        lines.append(
            f"- Recruiting agency (the SENDER, not the employer): {context.recruiter_company}"
        )
    if context.role_title:
        lines.append(f"- Role: {context.role_title}")
    if context.seniority:
        lines.append(f"- Seniority: {context.seniority}")
    if context.employment_type:
        lines.append(f"- Employment type: {context.employment_type}")
    if context.location:
        lines.append(f"- Location: {context.location}")
    if context.compensation:
        lines.append(f"- Compensation: {context.compensation}")
    if context.tech_stack:
        lines.append(f"- Tech stack: {', '.join(context.tech_stack)}")
    if context.job_url:
        lines.append(f"- Job posting: {context.job_url}")
    if context.summary:
        lines.append(f"- Summary: {context.summary}")
    return "\n".join(lines)


def _thread_block(thread: list[ThreadMessage]) -> str:
    """Render the recent thread oldest→newest, labelled by side, capped for length."""
    if not thread:
        return "(No prior messages — this is the first reply in the thread.)"
    lines: list[str] = []
    for message in thread[-_THREAD_MAX_MESSAGES:]:
        who = "You" if message.from_candidate else "Recruiter"
        body = (message.body or "").strip()[:_THREAD_BODY_CAP]
        lines.append(f"{who}: {body}")
    return "\n\n".join(lines)


def _greeting(recruiter_name: str | None) -> str:
    """How to open the reply — use the real name, never invent or bracket one."""
    if recruiter_name and recruiter_name.strip():
        return f'Address the recruiter by their name: "{recruiter_name.strip()}".'
    return (
        'No recruiter name is known — open with a natural greeting (e.g. "Hi there,") '
        "and do NOT invent a name or leave a bracketed placeholder."
    )


def _stage_guidance(stage: ConversationStage | None) -> str:
    """Stage-specific instruction for what KIND of reply to write (FR-10)."""
    if stage is ConversationStage.interview:
        return (
            "STAGE — INTERVIEW: an interview is already being arranged or has taken "
            "place. Do NOT re-introduce yourself or re-pitch fit points. CONFIRM and "
            "COORDINATE: confirm your availability/attendance for the proposed step, "
            "acknowledge what is already arranged, and ask only essential logistics "
            "(time, format, who you'll meet, anything to prepare)."
        )
    if stage is ConversationStage.offer:
        return (
            "STAGE — OFFER: an offer or compensation is on the table. Respond to it "
            "directly — express genuine interest and ask clear questions about the "
            "package, start date, or next steps. Do NOT re-introduce yourself or "
            "re-pitch fit points."
        )
    if stage in (ConversationStage.replied, ConversationStage.in_conversation):
        return (
            "STAGE — IN CONVERSATION: you are mid-thread and the recruiter already "
            "knows you. Do NOT start over or re-introduce yourself. Read the "
            "CONVERSATION SO FAR and reply to the recruiter's MOST RECENT message "
            "specifically: answer what they asked, provide what they requested, and "
            "move things forward (share availability, confirm details). Add a fit "
            "point only if it directly answers something they raised."
        )
    # new / researching / closed / unknown → an opening exchange
    return (
        "STAGE — FIRST CONTACT: this is an opening exchange. Briefly acknowledge the "
        "outreach, give TWO or THREE grounded fit points, and ask for the key missing "
        "details about the role (full description, tech, scope, process, compensation) "
        "before proposing a call or sharing availability."
    )


def build_draft_prompt(
    *,
    profile_text: str,
    context: DraftContext,
    tone: DraftTone,
    length_target: int,
    override: str | None = None,
) -> str:
    """Build the STAGE-AWARE drafting instruction for one conversation (FR-07).

    ``profile_text`` is the user's active CV/profile text — the sole source of
    truth for the candidate's experience. ``context`` carries the role/company
    facts, the recruiter's name, the conversation stage + prior thread, and the
    role's requirements that bound which fit points are allowed. ``tone`` selects
    the register and ``length_target`` the approximate word count. The raw response
    is parsed with ``DraftPayload.model_validate_json``.

    The instruction adapts to the conversation (FR-10): a first-contact thread gets
    an acknowledgement + grounded fit points + clarifying questions, while a thread
    already at the interview/offer stage gets a confirmation/coordination reply
    instead of a generic opening pitch — and the recruiter is always addressed by
    their real name, never a bracketed placeholder.

    When a per-action ``override`` template is configured (FR-14), it replaces the
    built-in instruction; the profile / role / company / requirements / key points /
    relevance / tone / length plus ``{recruiter_name}`` / ``{stage}`` / ``{role_facts}``
    / ``{thread}`` are substituted into their tokens (or appended when absent), so the
    candidate's profile is always part of the prompt.
    """
    tone_text = _TONE_GUIDANCE.get(tone, _TONE_GUIDANCE[DraftTone.warm_professional])
    company = context.hiring_company or "the hiring company"
    role = context.role_title or "the role"
    role_facts = _role_facts(context)
    thread_block = _thread_block(context.thread)
    if override is not None:
        return apply_prompt_override(
            override,
            {
                "profile": profile_text,
                "role": role,
                "company": company,
                "requirements": _bullets(context.position_requirements),
                "key_points": _bullets(context.key_points),
                "relevance": context.relevance_notes or "(none provided)",
                "tone": tone_text,
                "length": str(length_target),
                "recruiter_name": context.recruiter_name or "",
                "stage": context.stage.value if context.stage else "new",
                "role_facts": role_facts,
                "thread": thread_block,
            },
        )
    relevance_section = (
        "\nRELEVANCE NOTES (how the role maps to the candidate):\n"
        f'"""\n{context.relevance_notes}\n"""\n'
        if context.relevance_notes
        else "\nRELEVANCE NOTES: (none provided)\n"
    )

    return f"""You are a job seeker's outreach copilot. Write a SHORT, ready-to-send reply
to a recruiter about the role "{role}" at "{company}", in the FIRST PERSON as the
candidate, in a {tone_text} tone, in roughly {length_target} words.

{_greeting(context.recruiter_name)}

{_stage_guidance(context.stage)}

Return ONLY a single JSON object (no prose, no markdown fences) with EXACTLY these keys:

- "body": string            — the reply text, ready to send
- "included_points": array of strings — the fit points you actually used (may be empty
  when the stage does not call for pitching, e.g. confirming an interview)

HARD RULES (these protect the candidate's credibility):
1. Ground every fit point in BOTH the candidate's PROFILE below AND the role's
   REQUIREMENTS / KEY POINTS. If a point cannot be supported by the profile, OMIT it.
   NEVER invent experience, skills, titles, or numbers that are not in the profile.
2. NEVER write a bracketed placeholder such as "[Recruiter Name]", "[Company]" or
   "[Your Name]". Use the real values given below; if something is genuinely unknown,
   phrase around it naturally — never leave a blank for the user to fill in.
3. Match the CONVERSATION SO FAR and the STAGE above: do not repeat what was already
   said, and respond to what the recruiter wrote MOST RECENTLY.
4. Do NOT restate or summarize the job description back to the recruiter, and do NOT
   dump the candidate's whole CV — select only what is relevant to this role.
5. Keep the whole reply to roughly {length_target} words; favour brevity. Output valid
   JSON only — nothing before or after the object.

WHAT WE KNOW ABOUT THE ROLE:
{role_facts}

CONVERSATION SO FAR (oldest → newest):
{thread_block}

CANDIDATE PROFILE (the ONLY source of truth for the candidate's experience):
\"\"\"
{profile_text}
\"\"\"

ROLE REQUIREMENTS (what the position needs):
{_bullets(context.position_requirements)}

KEY POINTS ABOUT THE ROLE / COMPANY:
{_bullets(context.key_points)}
{relevance_section}"""
