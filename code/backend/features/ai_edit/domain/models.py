"""Domain model for the ai_edit feature (FR-19).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses + plain
:class:`enum.StrEnum` value objects, with **no** SQLAlchemy, FastAPI, or Pydantic
imports. These describe the STRUCTURED PROPOSED PATCH the ``ai_edit`` action returns
— the same shape whether it came from the LLM (validated by the application-layer
Pydantic payload) or is being replayed back on confirm to be applied.

The two invariants live here as types:

- ``EditTarget`` enumerates the ONLY four things one instruction may touch — the
  research brief, a conversation note, a new thread message, or a single whitelisted
  scalar field. There is no member for the profile/CV, ids, timestamps, or
  provenance: the off-limits set (FR-19) is unrepresentable, not merely rejected.
- ``WHITELISTED_FIELDS`` is the closed set of scalar fields a ``field`` op may name.

``before``/``after`` are kept as plain strings (the human-readable preview values the
UI shows); a ``message`` append has an empty ``before``; a refusal carries no ops.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field


class EditTarget(enum.StrEnum):
    """What a single FR-19 patch op acts on — the closed set of allowed targets.

    Deliberately NOT a member: the profile/goals (FR-01 owns those), ``id`` / foreign
    keys, audit timestamps, ``sources`` provenance, or analytics rows. The off-limits
    set is therefore unrepresentable in a valid op, not just validated away.
    """

    brief = "brief"  # the research brief (FR-06): company_summary / relevance_notes / …
    note = "note"  # the conversation's free-text notes (FR-09)
    message = "message"  # a NEW message appended to the thread (FR-09), stored verbatim
    field = "field"  # a single whitelisted scalar field (see WHITELISTED_FIELDS)


class EditOp(enum.StrEnum):
    """The kind of change an op performs.

    ``set`` overwrites a scalar / note / brief field with ``after``; ``append`` adds a
    new message to the thread (the only op valid for ``target=message``). Kept small
    and explicit so the apply step is a closed dispatch, never an eval.
    """

    set = "set"
    append = "append"


# The brief fields a ``target=brief`` op may rewrite — EXACTLY the user-editable set
# from ``EditBrief`` (FR-06). The cited ``sources``, the real ``researched_company``,
# the position source URL, AI ``fit_flags``, and server timestamps are excluded, so an
# AI-edit can never overwrite provenance (FR-19 off-limits / no-fabrication rule).
EDITABLE_BRIEF_FIELDS: frozenset[str] = frozenset(
    {
        "company_summary",
        "company_size",
        "news",
        "position_requirements",
        "position_responsibilities",
        "relevance_notes",
    }
)

# The scalar fields a ``target=field`` op may name (FR-19 §4). ``role_title`` /
# ``next_action`` / ``recruiter_company`` are free text; ``status`` / ``stage`` are
# validated against their enums when applied. ``recruiter_company`` lives on the
# linked contact, the rest on the conversation — the apply step routes each.
WHITELISTED_FIELDS: frozenset[str] = frozenset(
    {
        "role_title",
        "status",
        "stage",
        "next_action",
        "recruiter_company",
    }
)


@dataclass(frozen=True, slots=True)
class PatchOp:
    """One structured change in a proposed patch (FR-19 ``{op, target, field, before, after}``).

    ``target`` selects the object; ``field`` names the brief field or scalar field
    (``None`` for a ``note`` or ``message``, which have a single content slot);
    ``before`` is the current value rendered for the preview (empty for a brand-new
    message); ``after`` is the proposed new value / message body. All values are plain
    strings — the UI shows them verbatim as a before/after diff and the apply step
    coerces ``status``/``stage`` to their enums.
    """

    target: EditTarget
    op: EditOp
    after: str
    field: str | None = None
    before: str = ""


@dataclass(frozen=True, slots=True)
class AiEditResult:
    """The outcome of a ``ProposeAiEdit`` run — a grounded patch, or a refusal.

    ``grounded=True`` ⇒ ``proposed_patch`` holds one or more ops the user can preview
    and confirm; ``refusal_reason`` is ``None``. ``grounded=False`` ⇒ the instruction
    was out-of-scope, ungrounded, or off-limits (or the provider failed / its output
    never validated): ``proposed_patch`` is empty and ``refusal_reason`` explains why
    (NFR-06: refuse, never fabricate). Nothing is ever persisted by producing this.
    """

    grounded: bool
    proposed_patch: list[PatchOp] = field(default_factory=list)
    refusal_reason: str | None = None
