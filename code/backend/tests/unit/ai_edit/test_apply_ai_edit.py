"""Unit tests for the ApplyAiEdit use-case (FR-19 ai_edit — apply half).

ApplyAiEdit takes a CONFIRMED patch and persists it by routing each op to the EXISTING
write use-cases — ``EditBrief`` (FR-06), ``AppendMessage`` (FR-09), ``ChangeStage``
(FR-10), and the conversation/contact repos for whitelisted scalars. It re-validates
the whole patch first, so an off-limits op rejects the request (422) before any write,
and an unknown conversation is a 404.

All tests use the in-memory tracking/research fakes (no LLM — apply never calls one).

Scenarios (one per op type, the FR-19 acceptance set):
- brief op   → the brief field is updated via EditBrief; provenance untouched.
- note op    → the conversation's notes are set.
- message op → an OUTBOUND message is appended verbatim (no other field changes).
- field op   → a whitelisted scalar (role_title / next_action / status) is set.
- field op stage → a stage_event is written (FR-10 append-only transition).
- field op recruiter_company → the LINKED contact is updated.
- list brief field (news) → newline text is split back into a list.
- off-limits / malformed op → ValidationError (422), nothing written.
- unknown conversation → NotFoundError (404).
- empty patch → ValidationError.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.ai_edit.application.use_cases.apply_ai_edit import ApplyAiEdit
from features.ai_edit.domain.models import EditOp, EditTarget, PatchOp
from features.research.application.use_cases.edit_brief import EditBrief
from features.research.domain.models import Brief
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.domain.models import Contact, Conversation
from shared.db.enums import (
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
)
from shared.errors import NotFoundError, ValidationError
from tests.fakes.research_fakes import InMemoryResearchBriefRepository
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio


class _Fakes:
    def __init__(self) -> None:
        self.conversations = InMemoryConversationRepository()
        self.contacts = InMemoryContactRepository()
        self.messages = InMemoryMessageRepository()
        self.stage_events = InMemoryStageEventRepository()
        self.briefs = InMemoryResearchBriefRepository()

    def use_case(self) -> ApplyAiEdit:
        return ApplyAiEdit(
            conversations=self.conversations,
            contacts=self.contacts,
            edit_brief=EditBrief(briefs=self.briefs),
            append_message=AppendMessage(
                conversations=self.conversations, messages=self.messages
            ),
            change_stage=ChangeStage(
                conversations=self.conversations, stage_events=self.stage_events
            ),
        )


async def _seed(fakes: _Fakes, *, with_brief: bool = True) -> Conversation:
    contact = await fakes.contacts.add(
        Contact(name="Recruiter", recruiter_company="Old Agency", email="r@tp.com")
    )
    conv = await fakes.conversations.add(
        Conversation(
            contact_id=contact.id,  # type: ignore[arg-type]
            hiring_company="Globex Corp",
            role_title="Engineer",
            channel=Channel.email,
            direction=Direction.inbound,
            status=ConversationStatus.open,
            stage=ConversationStage.new,
            notes=None,
        )
    )
    if with_brief:
        await fakes.briefs.upsert(
            Brief(
                conversation_id=conv.id,  # type: ignore[arg-type]
                researched_company="Globex Corp",
                company_summary="Long summary.",
                news=["Old news item."],
                sources=[],
            )
        )
    return conv


# ---------------------------------------------------------------------------
# Per-op-type persistence
# ---------------------------------------------------------------------------


class TestApplyBriefOp:
    async def test_brief_summary_updated(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.brief,
            op=EditOp.set,
            field="company_summary",
            before="Long summary.",
            after="Short summary.",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        brief = await fakes.briefs.get_by_conversation(conv.id)
        assert brief is not None
        assert brief.company_summary == "Short summary."

    async def test_brief_edit_preserves_other_fields(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.brief,
            op=EditOp.set,
            field="company_summary",
            after="New.",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        brief = await fakes.briefs.get_by_conversation(conv.id)
        assert brief is not None
        # The cited company / news are untouched (provenance preserved).
        assert brief.researched_company == "Globex Corp"
        assert brief.news == ["Old news item."]

    async def test_list_brief_field_split_into_list(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.brief,
            op=EditOp.set,
            field="news",
            after="First item.\nSecond item.\n  \nThird item.",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        brief = await fakes.briefs.get_by_conversation(conv.id)
        assert brief is not None
        assert brief.news == ["First item.", "Second item.", "Third item."]


class TestApplyNoteOp:
    async def test_note_set(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.note,
            op=EditOp.set,
            after="They confirmed fully remote.",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.notes == "They confirmed fully remote."

    async def test_note_op_changes_no_other_field(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(target=EditTarget.note, op=EditOp.set, after="A note.")
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.role_title == "Engineer"  # unchanged
        assert stored.stage is ConversationStage.new
        assert fakes.messages.count() == 0


class TestApplyMessageOp:
    async def test_message_appended_verbatim(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        body = "Hi — just a quick nudge on the role.\n\nBest,\nMikhail"
        op = PatchOp(target=EditTarget.message, op=EditOp.append, after=body)
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        thread = await fakes.messages.list_by_conversation(conv.id)
        assert len(thread) == 1
        assert thread[0].body == body

    async def test_appended_message_is_outbound(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(target=EditTarget.message, op=EditOp.append, after="Nudge.")
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        thread = await fakes.messages.list_by_conversation(conv.id)
        assert thread[0].direction is Direction.outbound


class TestApplyFieldOp:
    async def test_role_title_set(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field, op=EditOp.set, field="role_title", after="Staff SRE"
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.role_title == "Staff SRE"

    async def test_next_action_set(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field,
            op=EditOp.set,
            field="next_action",
            after="Reply by Friday.",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.next_action == "Reply by Friday."

    async def test_status_set(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field, op=EditOp.set, field="status", after="snoozed"
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.status is ConversationStatus.snoozed

    async def test_stage_set_writes_stage_event(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        events_before = await fakes.stage_events.list_by_conversation(conv.id)
        op = PatchOp(
            target=EditTarget.field, op=EditOp.set, field="stage", after="researching"
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.stage is ConversationStage.researching
        events_after = await fakes.stage_events.list_by_conversation(conv.id)
        assert len(events_after) == len(events_before) + 1
        assert events_after[-1].to_stage is ConversationStage.researching

    async def test_recruiter_company_updates_contact(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field,
            op=EditOp.set,
            field="recruiter_company",
            after="New Talent Co",
        )
        await fakes.use_case().execute(conversation_id=conv.id, patch=[op])
        assert conv.contact_id is not None
        contact = await fakes.contacts.get(conv.contact_id)
        assert contact is not None
        assert contact.recruiter_company == "New Talent Co"


class TestApplyMultipleOps:
    async def test_two_field_ops_both_applied(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        ops = [
            PatchOp(
                target=EditTarget.field, op=EditOp.set, field="role_title", after="SRE"
            ),
            PatchOp(
                target=EditTarget.field,
                op=EditOp.set,
                field="next_action",
                after="Call Monday.",
            ),
        ]
        await fakes.use_case().execute(conversation_id=conv.id, patch=ops)
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.role_title == "SRE"
        assert stored.next_action == "Call Monday."


# ---------------------------------------------------------------------------
# Guardrail — off-limits / malformed ops reject the request before any write
# ---------------------------------------------------------------------------


class TestApplyValidation:
    async def test_off_limits_field_op_raises_validation(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field, op=EditOp.set, field="email", after="x@y.com"
        )
        with pytest.raises(ValidationError):
            await fakes.use_case().execute(conversation_id=conv.id, patch=[op])

    async def test_off_limits_op_writes_nothing(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        ops = [
            PatchOp(target=EditTarget.note, op=EditOp.set, after="A note"),
            PatchOp(target=EditTarget.field, op=EditOp.set, field="id", after="x"),
        ]
        with pytest.raises(ValidationError):
            await fakes.use_case().execute(conversation_id=conv.id, patch=ops)
        # The valid note op must NOT have been applied — all-or-nothing.
        stored = await fakes.conversations.get(conv.id)
        assert stored is not None
        assert stored.notes is None

    async def test_non_editable_brief_field_raises(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.brief, op=EditOp.set, field="sources", after="[]"
        )
        with pytest.raises(ValidationError):
            await fakes.use_case().execute(conversation_id=conv.id, patch=[op])

    async def test_invalid_stage_value_raises(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        op = PatchOp(
            target=EditTarget.field, op=EditOp.set, field="stage", after="not_a_stage"
        )
        with pytest.raises(ValidationError):
            await fakes.use_case().execute(conversation_id=conv.id, patch=[op])

    async def test_empty_patch_raises(self) -> None:
        fakes = _Fakes()
        conv = await _seed(fakes)
        with pytest.raises(ValidationError):
            await fakes.use_case().execute(conversation_id=conv.id, patch=[])


# ---------------------------------------------------------------------------
# 404 — unknown conversation
# ---------------------------------------------------------------------------


class TestApplyNotFound:
    async def test_unknown_conversation_raises_not_found(self) -> None:
        fakes = _Fakes()
        op = PatchOp(target=EditTarget.note, op=EditOp.set, after="x")
        with pytest.raises(NotFoundError):
            await fakes.use_case().execute(conversation_id=uuid4(), patch=[op])
