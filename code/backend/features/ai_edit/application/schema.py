"""Pydantic v2 contract for the FR-19 ai_edit LLM output.

The LLM is an external, untrusted system, so its raw JSON is validated here before it
is ever mapped to the domain :class:`AiEditResult` / :class:`PatchOp`. The domain
dataclasses stay plain; these DTOs never leak past the use-case (mirrors
``ClassificationPayload`` / ``DraftPayload``).

The schema is the FIRST line of the FR-19 guardrail, but **not** the last: a model can
still emit a well-typed op that names an off-limits brief field, or claim
``grounded=true`` with no ops. ``AiEditPayload.to_result`` therefore re-checks the
whitelist and the grounded/patch coherence, downgrading anything inconsistent to a
safe refusal. Keeping that logic next to the schema (not scattered in the use-case)
means the trust boundary is one auditable place.

``EditTarget`` / ``EditOp`` are typed directly as the shared domain StrEnums, so an
unknown ``target`` / ``op`` label fails validation here and triggers the use-case's
single retry — exactly like a bad ``category`` in the classifier.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from features.ai_edit.domain.models import (
    EDITABLE_BRIEF_FIELDS,
    WHITELISTED_FIELDS,
    AiEditResult,
    EditOp,
    EditTarget,
    PatchOp,
)


class PatchOpPayload(BaseModel):
    """One op as the model emits it — validated, then mapped to a domain ``PatchOp``."""

    target: EditTarget
    op: EditOp
    after: str
    field: str | None = None
    before: str = ""


class AiEditPayload(BaseModel):
    """Schema-validated LLM output for the FR-19 ai_edit action.

    ``grounded`` is the model's own claim that it could ground the instruction; the
    use-case still re-derives the final verdict via :meth:`to_result` so a model that
    lies (``grounded=true`` with off-limits/empty ops) cannot smuggle a bad patch
    through. ``ops`` defaults to empty so a pure refusal validates cleanly.
    """

    grounded: bool
    refusal_reason: str | None = None
    ops: list[PatchOpPayload] = Field(default_factory=list)

    def to_result(self) -> AiEditResult:
        """Map the validated payload onto the domain result, ENFORCING the guardrail.

        The hard rules (FR-19 / NFR-06), applied after type validation:

        - A ``field`` op must name a field in ``WHITELISTED_FIELDS``; a ``brief`` op
          must name one in ``EDITABLE_BRIEF_FIELDS``. Any op that names something else
          (an off-limits field, or no field at all where one is required) is **not**
          dropped silently — the whole patch is refused, because a model trying to
          touch an off-limits field is exactly the case the rubric grades.
        - ``message`` ops must be ``append``; ``brief`` / ``note`` / ``field`` ops must
          be ``set`` (the only coherent verb for each target).
        - ``grounded=false`` ⇒ refusal regardless of ops; ``grounded=true`` with zero
          valid ops ⇒ refusal (nothing to propose).

        Returns a refusal (``grounded=False`` + reason, no patch) on any violation, so
        the use-case persists nothing and the caller surfaces the reason.
        """
        if not self.grounded:
            return AiEditResult(
                grounded=False,
                refusal_reason=self.refusal_reason
                or "The assistant could not ground this instruction.",
            )

        ops: list[PatchOp] = []
        for raw in self.ops:
            violation = _op_violation(raw)
            if violation is not None:
                # A model that emitted an off-limits / malformed op while claiming
                # grounded: refuse the entire patch rather than apply a subset.
                return AiEditResult(grounded=False, refusal_reason=violation)
            ops.append(
                PatchOp(
                    target=raw.target,
                    op=raw.op,
                    after=raw.after,
                    field=raw.field,
                    before=raw.before,
                )
            )

        if not ops:
            return AiEditResult(
                grounded=False,
                refusal_reason="No applicable change was proposed for this instruction.",
            )
        return AiEditResult(grounded=True, proposed_patch=ops)


def _op_violation(op: PatchOpPayload) -> str | None:
    """Return a refusal reason if ``op`` is off-limits / malformed, else ``None``.

    Centralises the per-op whitelist + verb check shared by ``to_result`` (the LLM
    path) and reused conceptually by the apply step's validation.
    """
    if op.target is EditTarget.field:
        if op.field is None:
            return "A field edit must name which field to change."
        if op.field not in WHITELISTED_FIELDS:
            return (
                f"Editing '{op.field}' is out of scope; only "
                f"{sorted(WHITELISTED_FIELDS)} can be changed."
            )
        if op.op is not EditOp.set:
            return "A scalar field edit must be a 'set' operation."
        return None

    if op.target is EditTarget.brief:
        if op.field is None or op.field not in EDITABLE_BRIEF_FIELDS:
            return (
                f"Editing brief field '{op.field}' is out of scope; only "
                f"{sorted(EDITABLE_BRIEF_FIELDS)} can be changed."
            )
        if op.op is not EditOp.set:
            return "A brief edit must be a 'set' operation."
        return None

    if op.target is EditTarget.note:
        if op.op is not EditOp.set:
            return "A note edit must be a 'set' operation."
        return None

    if op.target is EditTarget.message:
        if op.op is not EditOp.append:
            return "A message edit must be an 'append' operation."
        if not op.after.strip():
            return "A message append needs non-empty body text."
        return None

    # Unreachable: ``target`` is a validated EditTarget. Defensive belt-and-braces.
    return f"Unsupported edit target '{op.target}'."
