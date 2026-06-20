"""Unit tests for the FR-19 ai_edit LLM-output schema + guardrail (``AiEditPayload``).

``AiEditPayload`` validates the untrusted LLM JSON, then ``to_result`` re-enforces the
NFR-06 guardrail: an off-limits or malformed op, or a ``grounded=true`` claim with no
valid ops, is downgraded to a SAFE REFUSAL (grounded=False + reason, no patch). These
tests pin that logic directly (no LLM, no I/O) because it is the trust boundary the
course rubric grades.

Scenarios:
- A well-formed in-scope payload (brief / note / message / field) → grounded patch.
- ``grounded=false`` → refusal with reason, empty patch.
- ``grounded=true`` but ops empty → refusal (nothing to propose).
- A ``field`` op naming an off-limits field (e.g. ``email``) → whole patch refused.
- A ``brief`` op naming a non-editable brief field (e.g. ``sources``) → refused.
- A ``field`` op with no field name → refused.
- Wrong verb per target (note/append, message/set) → refused.
- An unknown ``target`` / ``op`` label → Pydantic ValidationError (triggers retry).
"""

from __future__ import annotations

import pydantic
import pytest

from features.ai_edit.application.schema import AiEditPayload
from features.ai_edit.domain.models import EditOp, EditTarget


def _payload(**kwargs: object) -> AiEditPayload:
    return AiEditPayload.model_validate(kwargs)


# ---------------------------------------------------------------------------
# Happy path — well-formed in-scope ops map to a grounded patch
# ---------------------------------------------------------------------------


class TestGroundedPatch:
    def test_brief_op_is_grounded(self) -> None:
        result = _payload(
            grounded=True,
            ops=[
                {
                    "target": "brief",
                    "op": "set",
                    "field": "company_summary",
                    "before": "Long summary.",
                    "after": "Short summary.",
                }
            ],
        ).to_result()
        assert result.grounded is True
        assert result.refusal_reason is None
        assert len(result.proposed_patch) == 1
        assert result.proposed_patch[0].target is EditTarget.brief
        assert result.proposed_patch[0].field == "company_summary"
        assert result.proposed_patch[0].after == "Short summary."

    def test_note_op_is_grounded(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "note", "op": "set", "after": "They confirmed remote."}],
        ).to_result()
        assert result.grounded is True
        assert result.proposed_patch[0].target is EditTarget.note
        assert result.proposed_patch[0].op is EditOp.set

    def test_message_op_is_grounded(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "message", "op": "append", "after": "Just following up!"}],
        ).to_result()
        assert result.grounded is True
        assert result.proposed_patch[0].target is EditTarget.message
        assert result.proposed_patch[0].op is EditOp.append

    def test_field_op_is_grounded(self) -> None:
        result = _payload(
            grounded=True,
            ops=[
                {
                    "target": "field",
                    "op": "set",
                    "field": "next_action",
                    "before": "",
                    "after": "Reply by Friday.",
                }
            ],
        ).to_result()
        assert result.grounded is True
        assert result.proposed_patch[0].field == "next_action"

    def test_multiple_ops_preserved_in_order(self) -> None:
        result = _payload(
            grounded=True,
            ops=[
                {"target": "note", "op": "set", "after": "Note A"},
                {"target": "field", "op": "set", "field": "role_title", "after": "SRE"},
            ],
        ).to_result()
        assert len(result.proposed_patch) == 2
        assert result.proposed_patch[0].target is EditTarget.note
        assert result.proposed_patch[1].field == "role_title"


# ---------------------------------------------------------------------------
# Refusal — grounded=false, or grounded=true with nothing valid to propose
# ---------------------------------------------------------------------------


class TestRefusal:
    def test_grounded_false_refuses_with_reason(self) -> None:
        result = _payload(
            grounded=False, refusal_reason="That is out of scope."
        ).to_result()
        assert result.grounded is False
        assert result.refusal_reason == "That is out of scope."
        assert result.proposed_patch == []

    def test_grounded_false_without_reason_still_refuses(self) -> None:
        result = _payload(grounded=False).to_result()
        assert result.grounded is False
        assert result.refusal_reason  # a default reason is supplied
        assert result.proposed_patch == []

    def test_grounded_true_but_no_ops_is_refusal(self) -> None:
        # Claiming grounded with nothing to change is incoherent → refuse.
        result = _payload(grounded=True, ops=[]).to_result()
        assert result.grounded is False
        assert result.proposed_patch == []


# ---------------------------------------------------------------------------
# Guardrail — off-limits / malformed ops force a refusal of the WHOLE patch
# ---------------------------------------------------------------------------


class TestOffLimitsGuardrail:
    def test_field_op_with_off_limits_field_is_refused(self) -> None:
        # ``email`` is not in the whitelist (it is contact identity, off-limits).
        result = _payload(
            grounded=True,
            ops=[{"target": "field", "op": "set", "field": "email", "after": "x@y.com"}],
        ).to_result()
        assert result.grounded is False
        assert result.proposed_patch == []
        assert "email" in (result.refusal_reason or "")

    def test_field_op_missing_field_is_refused(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "field", "op": "set", "after": "something"}],
        ).to_result()
        assert result.grounded is False
        assert result.proposed_patch == []

    def test_brief_op_with_non_editable_field_is_refused(self) -> None:
        # ``sources`` is cited provenance — never editable (FR-19 off-limits).
        result = _payload(
            grounded=True,
            ops=[{"target": "brief", "op": "set", "field": "sources", "after": "[]"}],
        ).to_result()
        assert result.grounded is False
        assert result.proposed_patch == []

    def test_one_bad_op_refuses_the_whole_patch(self) -> None:
        # A valid note op + an off-limits field op → the entire patch is refused
        # (all-or-nothing; never apply a subset).
        result = _payload(
            grounded=True,
            ops=[
                {"target": "note", "op": "set", "after": "fine note"},
                {"target": "field", "op": "set", "field": "id", "after": "abc"},
            ],
        ).to_result()
        assert result.grounded is False
        assert result.proposed_patch == []

    def test_note_with_append_verb_is_refused(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "note", "op": "append", "after": "x"}],
        ).to_result()
        assert result.grounded is False

    def test_message_with_set_verb_is_refused(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "message", "op": "set", "after": "x"}],
        ).to_result()
        assert result.grounded is False

    def test_message_with_empty_body_is_refused(self) -> None:
        result = _payload(
            grounded=True,
            ops=[{"target": "message", "op": "append", "after": "   "}],
        ).to_result()
        assert result.grounded is False


# ---------------------------------------------------------------------------
# Validation — unknown target / op labels fail at the Pydantic boundary
# ---------------------------------------------------------------------------


class TestSchemaValidation:
    def test_unknown_target_raises(self) -> None:
        with pytest.raises(pydantic.ValidationError):
            _payload(
                grounded=True,
                ops=[{"target": "profile", "op": "set", "field": "cv", "after": "x"}],
            )

    def test_unknown_op_raises(self) -> None:
        with pytest.raises(pydantic.ValidationError):
            _payload(
                grounded=True,
                ops=[{"target": "note", "op": "delete", "after": "x"}],
            )

    def test_missing_grounded_raises(self) -> None:
        with pytest.raises(pydantic.ValidationError):
            _payload(ops=[])
