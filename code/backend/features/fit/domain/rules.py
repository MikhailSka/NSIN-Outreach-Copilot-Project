"""Pure decision rules for FR-08 fit/gap/confidence highlighting.

PURE domain layer (ADR-003): deterministic functions with **no** I/O and no side
effects — every output is a function of its arguments alone, so they are unit
tested directly. They translate the assembled :class:`FitContext` into a list of
advisory :class:`Flag` objects; they NEVER reject a conversation (FR-08 is
advisory), they only describe it.

The four primitives —

* :func:`compute_goal_fit` — does the role match the owner's targets? Substring
  match either way (``"architect"`` ⊂ ``"Cloud Architect"`` and vice-versa),
  case-insensitive; a target match always wins over an avoid match.
* :func:`compute_profile_gaps` — which position requirements have no supporting
  word (> 3 chars) in the CV text?
* :func:`compute_low_confidence` — which extraction fields fell below the
  confidence threshold?
* :func:`compute_ambiguity` — are the client and the recruiter two different,
  named orgs with no agency flag set (so "who is the employer?" is unclear)?

— are composed by :func:`build_flags` into the final advisory list.
"""

from __future__ import annotations

from uuid import UUID

from features.fit.domain.models import FitContext, Flag
from shared.db.enums import FlagSeverity, FlagType, FlagVerdict

# A requirement word shorter than this is too generic to count as evidence
# (e.g. "AWS", "Git", "at"), so it is ignored when matching against the CV.
_MIN_MATCH_WORD_LEN = 3

# Default confidence cutoff: a field strictly below this is "low confidence".
_DEFAULT_CONFIDENCE_THRESHOLD = 0.5


def compute_goal_fit(
    target_roles: list[str],
    avoid_roles: list[str],
    allow_strategic_exceptions: bool,
    role_title: str | None,
) -> tuple[FlagVerdict, FlagSeverity, str] | None:
    """Classify how the role title fits the owner's goals (FR-08, FR-01).

    Returns ``None`` when there is no role title to judge. Otherwise, with a
    case-insensitive substring comparison in either direction:

    * matches a **target** → ``on_target`` / ``info`` (target wins over avoid);
    * else matches an **avoid** role → ``off_target`` / ``warn``;
    * else → ``below_target`` / ``info`` when strategic exceptions are allowed,
      or ``off_target`` / ``warn`` when they are not.
    """
    if not role_title:
        return None

    role = role_title.lower()

    if any(_substr_match(t, role) for t in target_roles):
        return (
            FlagVerdict.on_target,
            FlagSeverity.info,
            f"On target — '{role_title}' matches your target roles.",
        )

    if any(_substr_match(a, role) for a in avoid_roles):
        return (
            FlagVerdict.off_target,
            FlagSeverity.warn,
            f"Off target — '{role_title}' matches a role you want to avoid.",
        )

    if allow_strategic_exceptions:
        return (
            FlagVerdict.below_target,
            FlagSeverity.info,
            f"Below target — '{role_title}' is not a stated target, "
            "but may still be worth a strategic look.",
        )

    return (
        FlagVerdict.off_target,
        FlagSeverity.warn,
        f"Off target — '{role_title}' does not match your target roles.",
    )


def _substr_match(role: str, role_title_lower: str) -> bool:
    """True when ``role`` and the (already-lowercased) title overlap as substrings.

    Matches in either direction so a broad target ("architect") catches a
    specific title ("Cloud Architect") and a specific target ("Cloud Architect")
    catches a broad title ("Architect"). An empty ``role`` never matches.
    """
    candidate = role.lower().strip()
    if not candidate:
        return False
    return candidate in role_title_lower or role_title_lower in candidate


def compute_profile_gaps(
    position_requirements: list[str],
    profile_text: str | None,
) -> list[str]:
    """Return the requirements with no supporting evidence in the CV (FR-08).

    A requirement is a **gap** when the profile text is empty, or when none of
    the requirement's words longer than three characters appears (case-
    insensitively) in the profile text. Short words are ignored as too generic
    to count as proof of experience.
    """
    if not profile_text:
        return list(position_requirements)

    haystack = profile_text.lower()
    gaps: list[str] = []
    for requirement in position_requirements:
        words = [
            w for w in requirement.lower().split() if len(w) > _MIN_MATCH_WORD_LEN
        ]
        if not any(word in haystack for word in words):
            gaps.append(requirement)
    return gaps


def compute_low_confidence(
    field_confidence: dict[str, float],
    threshold: float = _DEFAULT_CONFIDENCE_THRESHOLD,
) -> list[str]:
    """Return the field names whose confidence is strictly below ``threshold``."""
    return [name for name, score in field_confidence.items() if score < threshold]


def compute_ambiguity(
    is_via_agency: bool,
    hiring_company: str | None,
    recruiter_company: str | None,
) -> bool:
    """True when the real employer is unclear (FR-08).

    Ambiguous iff both a hiring company and a recruiter company are present, they
    differ, and the message was **not** explicitly flagged as coming via an
    agency — in which case it is unclear whether the recruiter *is* the employer.
    """
    if is_via_agency:
        return False
    if not hiring_company or not recruiter_company:
        return False
    return hiring_company != recruiter_company


def build_flags(conversation_id: UUID, context: FitContext) -> list[Flag]:
    """Assemble the full advisory flag list for a conversation (FR-08).

    Composes the four primitives into concrete :class:`Flag` objects: one
    ``goal_fit`` flag (when there is a role title), one ``profile_gap`` flag per
    unmatched requirement, one ``low_confidence`` flag per low field, and one
    ``ambiguous`` flag when the employer is unclear. Returns ``[]`` for a minimal
    context — flags only inform, they never reject.
    """
    flags: list[Flag] = []

    goal_fit = compute_goal_fit(
        context.target_roles,
        context.avoid_roles,
        context.allow_strategic_exceptions,
        context.role_title,
    )
    if goal_fit is not None:
        verdict, severity, message = goal_fit
        flags.append(
            Flag(
                conversation_id=conversation_id,
                type=FlagType.goal_fit,
                target=context.role_title or "",
                message=message,
                severity=severity,
                verdict=verdict,
            )
        )

    for requirement in compute_profile_gaps(
        context.position_requirements, context.profile_text
    ):
        flags.append(
            Flag(
                conversation_id=conversation_id,
                type=FlagType.profile_gap,
                target=requirement,
                message=(
                    "Possible gap — add context if you have relevant experience"
                ),
                severity=FlagSeverity.info,
            )
        )

    for field_name in compute_low_confidence(context.field_confidence):
        flags.append(
            Flag(
                conversation_id=conversation_id,
                type=FlagType.low_confidence,
                target=field_name,
                message=(
                    f"Low confidence on '{field_name}' — please verify this field."
                ),
                severity=FlagSeverity.info,
            )
        )

    if compute_ambiguity(
        context.is_via_agency, context.hiring_company, context.recruiter_company
    ):
        flags.append(
            Flag(
                conversation_id=conversation_id,
                type=FlagType.ambiguous,
                target="company",
                message=(
                    "Ambiguous employer — confirm whether the recruiter is the "
                    "hiring company or representing a client."
                ),
                severity=FlagSeverity.warn,
            )
        )

    return flags
