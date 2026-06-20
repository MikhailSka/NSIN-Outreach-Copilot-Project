"""Unit tests for build_draft_prompt (FR-07 application prompts).

The prompt builder is a pure function that accepts profile text, a
``DraftContext``, tone, and length target, and returns a non-empty string
containing the word "JSON".  Tests do NOT assert on prompt wording — only that
the contract is honoured (non-empty, contains "JSON").
"""

import pytest

from features.drafting.application.prompts import build_draft_prompt
from features.drafting.domain.models import DraftContext, ThreadMessage
from shared.db.enums import ConversationStage, DraftTone

pytestmark = pytest.mark.asyncio


_PROFILE = "5 years Python. Built REST APIs with FastAPI and PostgreSQL."

_CTX = DraftContext(
    hiring_company="Globex Corp",
    role_title="Staff Engineer",
    key_points=["Remote-first", "Series B"],
    position_requirements=["Python", "FastAPI"],
    relevance_notes="Strong Python match.",
)


class TestBuildDraftPromptContract:
    def test_returns_non_empty_string(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.warm_professional,
            length_target=150,
        )
        assert isinstance(result, str)
        assert len(result) > 0

    def test_contains_json_keyword(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.warm_professional,
            length_target=150,
        )
        assert "JSON" in result

    def test_formal_tone_produces_non_empty_prompt(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.formal,
            length_target=200,
        )
        assert len(result) > 0

    def test_casual_tone_produces_non_empty_prompt(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.casual,
            length_target=100,
        )
        assert len(result) > 0

    def test_minimal_context_still_returns_non_empty(self) -> None:
        """DraftContext with all defaults should still produce a valid prompt."""
        result = build_draft_prompt(
            profile_text="Some profile.",
            context=DraftContext(),
            tone=DraftTone.warm_professional,
            length_target=150,
        )
        assert isinstance(result, str)
        assert len(result) > 0
        assert "JSON" in result

    def test_length_target_variation_does_not_break_prompt(self) -> None:
        for length in (80, 150, 300):
            result = build_draft_prompt(
                profile_text=_PROFILE,
                context=_CTX,
                tone=DraftTone.warm_professional,
                length_target=length,
            )
            assert len(result) > 0


class TestBuildDraftPromptOverride:
    """FR-14: the ``draft`` action's per-action prompt override."""

    def test_override_template_uses_profile_and_role_tokens(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.warm_professional,
            length_target=150,
            override="Reply for {role} grounded in: {profile}",
        )
        assert "Staff Engineer" in result
        assert _PROFILE in result

    def test_override_without_tokens_still_includes_profile(self) -> None:
        # The candidate's profile must survive even a token-less override (the fit
        # points must stay grounded — never fabricated).
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.warm_professional,
            length_target=150,
            override="Write a friendly reply.",
        )
        assert "Write a friendly reply." in result
        assert _PROFILE in result

    def test_no_override_uses_builtin_prompt(self) -> None:
        result = build_draft_prompt(
            profile_text=_PROFILE,
            context=_CTX,
            tone=DraftTone.warm_professional,
            length_target=150,
            override=None,
        )
        assert "JSON" in result


def _prompt(context: DraftContext, **kwargs: object) -> str:
    return build_draft_prompt(
        profile_text=_PROFILE,
        context=context,
        tone=DraftTone.warm_professional,
        length_target=150,
        **kwargs,  # type: ignore[arg-type]
    )


class TestBuildDraftPromptStageAware:
    """FR-07/FR-10: addressed by name, no placeholders, branched on the stage."""

    def test_addresses_recruiter_by_name(self) -> None:
        result = _prompt(DraftContext(recruiter_name="Marta Jeziak"))
        assert "Marta Jeziak" in result

    def test_forbids_bracketed_placeholders(self) -> None:
        result = _prompt(_CTX)
        # The literal placeholder appears only inside the rule that forbids it.
        assert "[Recruiter Name]" in result
        assert "placeholder" in result.lower()

    def test_interview_stage_asks_to_confirm_not_pitch(self) -> None:
        result = _prompt(DraftContext(stage=ConversationStage.interview))
        assert "INTERVIEW" in result
        assert "CONFIRM" in result

    def test_offer_stage_responds_to_the_offer(self) -> None:
        result = _prompt(DraftContext(stage=ConversationStage.offer))
        assert "OFFER" in result

    def test_in_conversation_stage_replies_to_latest(self) -> None:
        result = _prompt(DraftContext(stage=ConversationStage.in_conversation))
        assert "IN CONVERSATION" in result

    def test_new_stage_is_first_contact(self) -> None:
        assert "FIRST CONTACT" in _prompt(DraftContext(stage=ConversationStage.new))

    def test_unknown_stage_defaults_to_first_contact(self) -> None:
        assert "FIRST CONTACT" in _prompt(DraftContext())

    def test_includes_the_prior_thread_labelled_by_side(self) -> None:
        result = _prompt(
            DraftContext(
                stage=ConversationStage.in_conversation,
                thread=[
                    ThreadMessage(from_candidate=False, body="Are you available Tuesday?"),
                    ThreadMessage(from_candidate=True, body="Tuesday works for me."),
                ],
            )
        )
        assert "CONVERSATION SO FAR" in result
        assert "Are you available Tuesday?" in result
        assert "Recruiter:" in result
        assert "You:" in result

    def test_role_facts_render_known_position_detail(self) -> None:
        result = _prompt(
            DraftContext(
                hiring_company="Point72",
                location="Warsaw",
                compensation="PLN 30k",
                tech_stack=["Python", "Kafka"],
            )
        )
        assert "Point72" in result
        assert "Warsaw" in result
        assert "Kafka" in result

    def test_override_exposes_recruiter_stage_and_thread_tokens(self) -> None:
        result = _prompt(
            DraftContext(
                recruiter_name="Marta",
                stage=ConversationStage.interview,
                thread=[ThreadMessage(from_candidate=False, body="Let's schedule a call.")],
            ),
            override="To {recruiter_name} at stage {stage}. Thread: {thread}",
        )
        assert "To Marta at stage interview" in result
        assert "Let's schedule a call." in result
