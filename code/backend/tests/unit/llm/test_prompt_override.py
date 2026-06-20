"""Unit tests for the FR-14 prompt-override helper.

``apply_prompt_override`` renders an operator-supplied override template with named
content blocks. The load-bearing guarantee is that an override **can never drop the
content** the action operates on: a token the template references is substituted there,
and any token it omits is APPENDED under a labelled block — so a careless override that
forgets ``{message}`` still receives the message.
"""

from shared.llm.prompt_override import apply_prompt_override


class TestPlaceholderSubstitution:
    def test_referenced_token_is_substituted_in_place(self) -> None:
        out = apply_prompt_override(
            "Classify this: {message}", {"message": "hello world"}
        )
        assert out == "Classify this: hello world"

    def test_multiple_tokens_substituted(self) -> None:
        out = apply_prompt_override(
            "I: {instruction}\nC: {context}",
            {"instruction": "do x", "context": "ctx"},
        )
        assert "do x" in out
        assert "ctx" in out


class TestMissingTokenIsAppended:
    def test_omitted_token_is_appended_so_content_survives(self) -> None:
        # The template never mentions {message}; the content must still be present.
        out = apply_prompt_override("Just classify it.", {"message": "the body"})
        assert "Just classify it." in out
        assert "the body" in out
        assert "MESSAGE:" in out  # appended under an upper-cased label

    def test_partial_template_appends_only_the_missing_tokens(self) -> None:
        out = apply_prompt_override(
            "Instruction: {instruction}",
            {"instruction": "do x", "context": "extra ctx"},
        )
        # instruction substituted in place, context appended.
        assert "Instruction: do x" in out
        assert "extra ctx" in out
        assert "CONTEXT:" in out
        # instruction is not duplicated as an appended block.
        assert "INSTRUCTION:" not in out


class TestSafetyWithBraces:
    def test_unknown_braces_in_template_are_left_verbatim(self) -> None:
        # A JSON example in the override must not raise or get mangled.
        out = apply_prompt_override(
            'Return {"k": 1} for {message}', {"message": "x"}
        )
        assert '{"k": 1}' in out
        assert "for x" in out

    def test_malformed_format_string_does_not_raise(self) -> None:
        # A lone brace would break str.format; the helper appends instead of raising.
        out = apply_prompt_override("a lone { brace", {"message": "body"})
        assert "body" in out
