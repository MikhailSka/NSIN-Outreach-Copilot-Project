"""Pure domain rules for the tracking feature (FR-09/FR-10/FR-11).

No I/O, no SQLAlchemy, no FastAPI — only stdlib plus the shared enum/errors.
These functions are the single source of truth for the decisions the tracker makes:
the ``needs_response`` queue indicator (FR-09), the "closing requires an outcome"
guard (FR-10), and the FR-11 duplicate-detection primitives (``normalize_email`` for
the strong key, ``name_similarity`` for the weak fuzzy signal). Use-cases
(application layer) call them; the HTTP boundary maps the raised
:class:`ValidationError` to a 422.
"""

from collections.abc import Sequence
from difflib import SequenceMatcher

from features.tracking.domain.models import Message
from shared.db.enums import ConversationOutcome, ConversationStage, Direction
from shared.errors import ValidationError


def compute_needs_response(messages: Sequence[Message]) -> bool:
    """Return ``True`` when the conversation is awaiting the owner's reply (FR-09).

    The rule is: the conversation needs a response iff the **most recent** message
    (by ``sent_at``) is :attr:`Direction.inbound`. An empty thread → ``False``.

    The most recent message is chosen by ``sent_at``, never by insertion order, so
    out-of-order appends (e.g. a back-filled older message) cannot flip the flag.
    """
    if not messages:
        return False
    latest = max(messages, key=lambda m: m.sent_at)
    return latest.direction is Direction.inbound


# Linear pipeline order used for monotonic stage advancement (FR-10). ``researching``
# is an internal prep state (not thread-observable) and ``closed`` is terminal/manual —
# the AI classifier never *targets* either, but both may appear as a *current* stage, so
# they still need a rank for the no-regress comparison.
_STAGE_RANK: dict[ConversationStage, int] = {
    ConversationStage.new: 0,
    ConversationStage.researching: 1,
    ConversationStage.replied: 2,
    ConversationStage.in_conversation: 3,
    ConversationStage.interview: 4,
    ConversationStage.offer: 5,
    ConversationStage.closed: 6,
}


def structural_stage_floor(messages: Sequence[Message]) -> ConversationStage:
    """A reliable lower bound on the stage derived from message *directions* alone.

    Independent of any LLM read: once the owner has replied at least once the
    conversation simply cannot still be ``new``. Paired with the LLM classifier
    (:class:`ClassifyStage`) so a flaky or unavailable model can never leave a thread
    the owner has clearly engaged with stuck at ``new``.

    - no outbound message  -> ``new`` (only the recruiter has written so far)
    - we replied, they wrote 2+ times -> ``in_conversation`` (a real back-and-forth)
    - we replied once       -> ``replied`` (engaged, but still early)

    The floor never reaches ``interview``/``offer`` — those need message *content*, which
    only the LLM reads — so the floor can never *falsely* promote a thread that far.
    """
    outbound = sum(1 for m in messages if m.direction is Direction.outbound)
    inbound = sum(1 for m in messages if m.direction is Direction.inbound)
    if outbound == 0:
        return ConversationStage.new
    if inbound >= 2:
        return ConversationStage.in_conversation
    return ConversationStage.replied


def advance_stage(
    current: ConversationStage, *candidates: ConversationStage | None
) -> ConversationStage:
    """Return the furthest-along stage among ``current`` and ``candidates`` — never
    regressing (FR-10 monotonic AI advancement).

    The AI may only ever push a conversation FORWARD: it never reopens a ``closed``
    one and never downgrades a stage a human (or ``mark_sent``) already advanced past
    the AI's read. ``closed`` is therefore never accepted from a *candidate* (only a
    human closes a conversation, with an outcome); a ``None`` candidate (LLM degraded)
    is ignored, leaving the structural floor to decide.
    """
    best = current
    for candidate in candidates:
        if candidate is None or candidate is ConversationStage.closed:
            continue
        if _STAGE_RANK[candidate] > _STAGE_RANK[best]:
            best = candidate
    return best


def ensure_outcome_for_close(
    stage: ConversationStage, outcome: ConversationOutcome | None
) -> None:
    """Guard the close transition (FR-10): a ``closed`` conversation must have an
    outcome (``won`` or ``lost``).

    Raises :class:`ValidationError` when ``stage`` is :attr:`ConversationStage.closed`
    and ``outcome`` is ``None``. Any non-closed stage is unconstrained (no raise).
    """
    if stage is ConversationStage.closed and outcome is None:
        raise ValidationError(
            "Closing a conversation requires an outcome (won or lost)"
        )


def normalize_email(email: str) -> str:
    """Normalize an email for the FR-11 strong-key match: trim then lowercase.

    The recruiter email is the strong dedupe key — a second message from the same
    address (modulo surrounding whitespace and case) must resolve to the *same*
    contact, so callers normalize before :meth:`ContactRepository.get_by_email`.
    """
    return email.strip().lower()


def name_similarity(a: str | None, b: str | None) -> float:
    """Return a 0..1 fuzzy similarity between two contact names (FR-11 weak signal).

    Uses :class:`difflib.SequenceMatcher` over the *normalized* names (trimmed and
    lowercased) so case and surrounding whitespace do not lower an otherwise exact
    match. Returns ``0.0`` when either name is falsy (``None`` or empty) — a name we
    don't have can never be a fuzzy duplicate. This is an advisory signal only: the
    use-case surfaces a "possible duplicate" suggestion above a threshold, it never
    auto-merges.
    """
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.strip().lower(), b.strip().lower()).ratio()
