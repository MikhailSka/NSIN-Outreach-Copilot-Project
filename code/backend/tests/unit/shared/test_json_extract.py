"""Unit tests for the shared LLM-JSON extractor (robust to chatty providers)."""

from __future__ import annotations

from shared.llm.json_extract import extract_json_text


class TestExtractJsonText:
    def test_passes_clean_json_through(self) -> None:
        assert extract_json_text('{"a": 1}') == '{"a": 1}'

    def test_strips_markdown_fences(self) -> None:
        raw = '```json\n{"is_recruitment": false, "category": "newsletter"}\n```'
        assert extract_json_text(raw) == (
            '{"is_recruitment": false, "category": "newsletter"}'
        )

    def test_strips_reasoning_prose(self) -> None:
        raw = 'Sure! Here is the result:\n{"ok": true}\nLet me know if you need more.'
        assert extract_json_text(raw) == '{"ok": true}'

    def test_recovers_array(self) -> None:
        assert extract_json_text("noise [1, 2, 3] trailing") == "[1, 2, 3]"

    def test_returns_stripped_input_when_no_json(self) -> None:
        assert extract_json_text("  not json at all  ") == "not json at all"
