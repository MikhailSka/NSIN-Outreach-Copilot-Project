"""ApplyAiEdit use case (FR-19 ai_edit — the apply half).

Takes a CONFIRMED patch (the user previewed the before/after and clicked apply) and
persists it by routing each op to the EXISTING tracker/research write use-cases — it
writes no SQL of its own (ADR-003: one write path per concern). Per op:

- ``target=brief``   → :class:`EditBrief` (FR-06 partial brief edit; provenance kept)
- ``target=note``    → conversation ``notes`` update via the repo (the PATCH path)
- ``target=message`` → :class:`AppendMessage` (FR-09 verbatim append; needs_response recomputed)
- ``target=field``   → ``status`` / ``next_action`` / ``role_title`` / ``recruiter_company``
  via the conversation/contact repos, and ``stage`` via :class:`ChangeStage` (FR-10
  append-only transition)

The whole thing runs inside the request's session, so it shares one transaction (the
HTTP layer's ``get_session`` commits/rolls back once) — a partial failure does not
half-apply. The patch is RE-VALIDATED against the same whitelist the propose step used
(:func:`validate_op`), so a hand-crafted apply body that names an off-limits field is a
:class:`ValidationError` → 422, never a write. An unknown conversation is a
:class:`NotFoundError` → 404 (surfaced by the write use-cases / the explicit check).

Depends only on the existing use-cases + the two repos as ports — unit-tested against
in-memory fakes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from features.ai_edit.application.schema import PatchOpPayload, _op_violation
from features.ai_edit.domain.models import (
    EDITABLE_BRIEF_FIELDS,
    AiEditResult,
    EditTarget,
    PatchOp,
)
from features.research.application.use_cases.edit_brief import EditBrief
from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
)
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.domain.models import Conversation
from shared.analytics.recording import record_action_safely
from shared.db.enums import (
    ActionEventType,
    Channel,
    ConversationOutcome,
    ConversationStage,
    ConversationStatus,
    Direction,
    MessageSource,
)
from shared.errors import NotFoundError, ValidationError

# Brief fields that are LIST-typed in the domain (FR-06): the patch carries them as
# newline-separated text (the prompt rendered them as bullets), so the apply step
# splits ``after`` back into a list. The rest are plain string fields.
_LIST_BRIEF_FIELDS = frozenset({"news", "position_requirements", "position_responsibilities"})


def validate_op(op: PatchOp) -> None:
    """Raise :class:`ValidationError` if ``op`` is off-limits / malformed (FR-19).

    The apply-side mirror of the propose-side schema check: it reuses the SAME
    ``_op_violation`` predicate so the two paths can never diverge. The HTTP layer maps
    the ``ValidationError`` to 422, so a confirmed patch that targets an off-limits
    field is rejected before any write.
    """
    violation = _op_violation(
        PatchOpPayload(
            target=op.target, op=op.op, after=op.after, field=op.field, before=op.before
        )
    )
    if violation is not None:
        raise ValidationError(violation)


class ApplyAiEdit:
    """Apply a confirmed FR-19 patch by routing each op to the existing write paths."""

    def __init__(
        self,
        conversations: ConversationRepository,
        contacts: ContactRepository,
        edit_brief: EditBrief,
        append_message: AppendMessage,
        change_stage: ChangeStage,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._conversations = conversations
        self._contacts = contacts
        self._edit_brief = edit_brief
        self._append_message = append_message
        self._change_stage = change_stage
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self, *, conversation_id: UUID, patch: Sequence[PatchOp]
    ) -> AiEditResult:
        """Apply every op in ``patch`` and return the patch as applied.

        Validates the whole patch first (so an off-limits op rejects the request as a
        whole, before any write), then applies each op in order through the existing
        use-cases. Returns an ``AiEditResult(grounded=True, proposed_patch=patch)`` —
        the confirmed ops, now persisted — for the caller to echo back.
        """
        if not patch:
            raise ValidationError("No operations to apply.")

        # Reject the whole patch up front if any op is off-limits/malformed — an
        # all-or-nothing gate before we touch the DB.
        for op in patch:
            validate_op(op)

        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        for op in patch:
            await self._apply_op(conversation_id, conversation, op)
            # Re-read so a later op in the same patch sees prior writes (e.g. two
            # field sets); cheap against the request-scoped session/identity map.
            refreshed = await self._conversations.get(conversation_id)
            if refreshed is not None:
                conversation = refreshed

        # Record ONE ``ai_edit`` action for the confirmed apply (the moment is the event
        # date — no source date for the edit). One row per applied patch regardless of op
        # count; the inner ``AppendMessage`` is recorder-free so a message op never also
        # records ``message_added`` (no double-count). Best-effort (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.ai_edit,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )
        return AiEditResult(grounded=True, proposed_patch=list(patch))

    async def _apply_op(
        self, conversation_id: UUID, conversation: Conversation, op: PatchOp
    ) -> None:
        if op.target is EditTarget.brief:
            await self._apply_brief(conversation_id, op)
        elif op.target is EditTarget.note:
            await self._apply_note(conversation, op)
        elif op.target is EditTarget.message:
            await self._apply_message(conversation_id, conversation, op)
        elif op.target is EditTarget.field:
            await self._apply_field(conversation_id, conversation, op)
        else:  # pragma: no cover - validate_op already rejected anything else
            raise ValidationError(f"Unsupported edit target '{op.target}'.")

    async def _apply_brief(self, conversation_id: UUID, op: PatchOp) -> None:
        """Route a brief op through ``EditBrief`` (partial update; provenance kept)."""
        assert op.field is not None and op.field in EDITABLE_BRIEF_FIELDS  # validate_op
        value: object = (
            _split_list(op.after) if op.field in _LIST_BRIEF_FIELDS else op.after
        )
        await self._edit_brief.execute(conversation_id=conversation_id, **{op.field: value})

    async def _apply_note(self, conversation: Conversation, op: PatchOp) -> None:
        """Set the conversation's free-text notes (same write path as PATCH)."""
        await self._conversations.update(replace(conversation, notes=op.after))

    async def _apply_message(
        self, conversation_id: UUID, conversation: Conversation, op: PatchOp
    ) -> None:
        """Append a NEW message verbatim through ``AppendMessage`` (FR-09).

        A drafted reply/nudge is ``outbound``; pasted received text is ``inbound``.
        FR-19 stores it verbatim and never auto-sends (FR-15) — appending to the
        thread is not transmitting. Stored with ``source=manual`` (the user-initiated
        kind) and ``sent_at=now`` via the use-case's default channel handling.
        """
        from datetime import UTC, datetime

        await self._append_message.execute(
            conversation_id=conversation_id,
            body=op.after,
            direction=Direction.outbound,
            channel=conversation.channel or Channel.email,
            source=MessageSource.manual,
            sent_at=datetime.now(UTC),
        )

    async def _apply_field(
        self, conversation_id: UUID, conversation: Conversation, op: PatchOp
    ) -> None:
        """Set a single whitelisted scalar (FR-19 §4), routing each to its write path."""
        field = op.field
        if field == "stage":
            # An append-only transition (FR-10); closing requires an outcome.
            to_stage = _coerce_enum(ConversationStage, op.after, "stage")
            outcome = (
                ConversationOutcome.lost
                if to_stage is ConversationStage.closed
                else None
            )
            await self._change_stage.execute(
                conversation_id=conversation_id, to_stage=to_stage, outcome=outcome
            )
        elif field == "status":
            status = _coerce_enum(ConversationStatus, op.after, "status")
            await self._conversations.update(replace(conversation, status=status))
        elif field == "role_title":
            await self._conversations.update(replace(conversation, role_title=op.after))
        elif field == "next_action":
            await self._conversations.update(replace(conversation, next_action=op.after))
        elif field == "recruiter_company":
            await self._apply_recruiter_company(conversation, op.after)
        else:  # pragma: no cover - validate_op already rejected anything else
            raise ValidationError(f"Editing '{field}' is out of scope.")

    async def _apply_recruiter_company(
        self, conversation: Conversation, value: str
    ) -> None:
        """Set the LINKED contact's ``recruiter_company`` (it lives on the contact)."""
        if conversation.contact_id is None:
            raise ValidationError("This conversation has no contact to edit.")
        contact = await self._contacts.get(conversation.contact_id)
        if contact is None:
            raise NotFoundError("The conversation's contact does not exist.")
        await self._contacts.update(replace(contact, recruiter_company=value))


def _split_list(value: str) -> list[str]:
    """Split newline-separated text back into a list of trimmed, non-empty items."""
    return [line.strip() for line in value.splitlines() if line.strip()]


def _coerce_enum(enum_cls, value: str, label: str):  # noqa: ANN001, ANN201
    """Coerce ``value`` to ``enum_cls`` or raise a 422 ``ValidationError``.

    The propose step already constrains these to the listed labels, but a confirmed
    apply body is re-validated (it may be hand-crafted), so an unknown ``status`` /
    ``stage`` value is a clear 422 rather than an uncaught ``ValueError``.
    """
    try:
        return enum_cls(value)
    except ValueError:
        allowed = [m.value for m in enum_cls]
        raise ValidationError(
            f"Invalid {label} '{value}'; must be one of {allowed}."
        ) from None
