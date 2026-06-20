"""Per-action prompt-override behaviour for the extract / research / ai_edit builders.

FR-14 lets each action's prompt builder accept an optional override template. These
assert the shared contract for the three builders not covered by their own prompt-test
modules (``filter`` lives in ``tests/unit/intake``, ``draft`` in ``tests/unit/drafting``):

- a stored override template is USED (with its content tokens substituted), and
- the runtime content is STILL included even when the template omits the token, and
- ``override=None`` falls back to the built-in prompt (the JSON contract).
"""

from features.ai_edit.application.prompts import EditGrounding, build_ai_edit_prompt
from features.extraction.application.prompts import build_extraction_prompt
from features.research.application.prompts import build_research_prompt


class TestExtractOverride:
    def test_override_uses_message_token(self) -> None:
        out = build_extraction_prompt(
            "Recruiter note body", override="Pull fields from: {message}"
        )
        assert out == "Pull fields from: Recruiter note body"

    def test_override_without_token_still_includes_message(self) -> None:
        body = "Senior role at Globex, remote."
        out = build_extraction_prompt(body, override="Extract the opportunity.")
        assert "Extract the opportunity." in out
        assert body in out

    def test_no_override_uses_builtin(self) -> None:
        out = build_extraction_prompt("x", override=None)
        assert "JSON" in out


class TestResearchOverride:
    def test_override_uses_company_and_sources_tokens(self) -> None:
        out = build_research_prompt(
            company="Globex",
            sources_text="Globex builds energy software.",
            job_page=None,
            profile_text=None,
            goals_summary=None,
            override="Research {company} using: {sources}",
        )
        assert "Globex" in out
        assert "Globex builds energy software." in out

    def test_override_without_tokens_still_includes_sources(self) -> None:
        out = build_research_prompt(
            company="Globex",
            sources_text="A grounding snippet about Globex.",
            job_page=None,
            profile_text=None,
            goals_summary=None,
            override="Write a brief.",
        )
        assert "Write a brief." in out
        assert "A grounding snippet about Globex." in out

    def test_no_override_uses_builtin(self) -> None:
        out = build_research_prompt(
            company="Globex",
            sources_text="src",
            job_page=None,
            profile_text=None,
            goals_summary=None,
            override=None,
        )
        assert "JSON" in out


_GROUNDING = EditGrounding(
    role_title="Staff Engineer",
    status="open",
    stage="in_conversation",
    notes="Met at conf.",
    thread=["INBOUND: Are you available?"],
)


class TestAiEditOverride:
    def test_override_uses_instruction_and_state_tokens(self) -> None:
        out = build_ai_edit_prompt(
            instruction="Set stage to interview",
            context=None,
            grounding=_GROUNDING,
            override="Do: {instruction}\nState:\n{state}",
        )
        assert "Set stage to interview" in out
        # The current editable state is injected, so the model proposes a real diff.
        assert "Staff Engineer" in out
        assert "in_conversation" in out

    def test_override_without_tokens_still_includes_instruction_and_state(self) -> None:
        out = build_ai_edit_prompt(
            instruction="Rename the role",
            context=None,
            grounding=_GROUNDING,
            override="Propose a patch.",
        )
        assert "Propose a patch." in out
        assert "Rename the role" in out
        assert "Staff Engineer" in out  # grounding survives

    def test_no_override_uses_builtin(self) -> None:
        out = build_ai_edit_prompt(
            instruction="x",
            context=None,
            grounding=_GROUNDING,
            override=None,
        )
        assert "JSON" in out
