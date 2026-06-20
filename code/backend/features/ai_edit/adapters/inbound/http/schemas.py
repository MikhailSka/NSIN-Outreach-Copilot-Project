"""Pydantic v2 request/response models for the FR-19 ai_edit API.

HTTP boundary DTOs — they never leak into the domain or application layers. The
propose endpoint takes an instruction (+ optional pasted context) and returns either a
structured patch (``grounded=true``) or a refusal (``grounded=false`` + reason); the
apply endpoint takes a confirmed patch and persists it.

``PatchOpModel`` is the wire shape of one op, deliberately the SAME field set as the
domain :class:`PatchOp` so the patch the propose endpoint returns can be sent straight
back to the apply endpoint unchanged (propose → preview → confirm → apply round-trip).
``target`` / ``op`` serialize to their string values because the domain enums are
:class:`enum.StrEnum`.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from features.ai_edit.domain.models import EditOp, EditTarget


class AiEditRequest(BaseModel):
    """``POST /conversations/{id}/ai-edit`` body — the instruction to propose.

    ``instruction`` is the user's plain-language request (non-empty). ``context`` is
    optional pasted grounding (a job link, a recruiter snippet); empty/garbled is
    treated as no extra context.
    """

    instruction: str = Field(min_length=1)
    context: str | None = None


class PatchOpModel(BaseModel):
    """One structured op (mirrors the domain ``PatchOp``: target/op/field/before/after)."""

    target: EditTarget
    op: EditOp
    after: str
    field: str | None = None
    before: str = ""


class AiEditResponse(BaseModel):
    """The proposed patch, or a refusal (``POST .../ai-edit`` result).

    ``grounded=true`` ⇒ ``proposed_patch`` holds the ops the user previews/confirms and
    ``refusal_reason`` is null. ``grounded=false`` ⇒ ``proposed_patch`` is empty and
    ``refusal_reason`` explains why (NFR-06). Nothing is persisted by this endpoint.
    """

    grounded: bool
    refusal_reason: str | None = None
    proposed_patch: list[PatchOpModel] = Field(default_factory=list)


class ApplyAiEditRequest(BaseModel):
    """``POST /conversations/{id}/ai-edit/apply`` body — the CONFIRMED patch.

    Accepts the patch under ``patch`` (the natural name) or ``ops`` (the LLM-output
    name), so the client can post back exactly what propose returned. Validation that
    the ops target only allowed fields happens in the use-case (off-limits → 422).
    """

    patch: list[PatchOpModel] | None = None
    ops: list[PatchOpModel] | None = None

    def operations(self) -> list[PatchOpModel]:
        """Return the ops regardless of which key the client used (``patch`` or ``ops``)."""
        return self.patch if self.patch is not None else (self.ops or [])
