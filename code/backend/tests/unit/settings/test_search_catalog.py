"""Unit tests for the SearchOllamaCatalog use-case (SET-2).

SearchOllamaCatalog is a PURE, in-memory filter over a curated, popularity-ordered
catalog of downloadable Ollama models — it backs the "Browse models" UI and never
performs I/O.

Scenarios:
- A blank/None query returns the WHOLE catalog (in order).
- A name query ("coder") returns only the matching entries.
- A description-word query matches on the description, not just the name.
- An unknown query returns an empty tuple.
"""

from features.settings.application.use_cases.search_catalog import (
    OLLAMA_CATALOG,
    SearchOllamaCatalog,
)
from features.settings.domain.models import CatalogModel


class TestSearchCatalogFullList:
    def test_none_query_returns_full_catalog(self) -> None:
        result = SearchOllamaCatalog().execute(None)
        assert result == OLLAMA_CATALOG

    def test_blank_query_returns_full_catalog(self) -> None:
        result = SearchOllamaCatalog().execute("   ")
        assert result == OLLAMA_CATALOG

    def test_missing_query_returns_full_catalog(self) -> None:
        # The argument defaults to None (the endpoint passes nothing when absent).
        result = SearchOllamaCatalog().execute()
        assert result == OLLAMA_CATALOG

    def test_catalog_entries_are_catalog_models(self) -> None:
        assert all(isinstance(m, CatalogModel) for m in OLLAMA_CATALOG)


class TestSearchCatalogByName:
    def test_coder_matches_only_code_models(self) -> None:
        result = SearchOllamaCatalog().execute("coder")
        names = [m.name for m in result]
        assert names == ["qwen2.5-coder", "deepseek-coder-v2", "codellama"]

    def test_match_is_case_insensitive(self) -> None:
        result = SearchOllamaCatalog().execute("CODER")
        names = {m.name for m in result}
        assert names == {"qwen2.5-coder", "deepseek-coder-v2", "codellama"}

    def test_preserves_catalog_order(self) -> None:
        # "llama" appears in several names; order must follow OLLAMA_CATALOG.
        result = SearchOllamaCatalog().execute("llama")
        full_order = [m.name for m in OLLAMA_CATALOG]
        matched = [m.name for m in result]
        assert matched == [n for n in full_order if "llama" in n.lower()]


class TestSearchCatalogByDescription:
    def test_matches_a_description_word(self) -> None:
        # "vision" is in the description of the multimodal models, not their names.
        result = SearchOllamaCatalog().execute("vision")
        names = {m.name for m in result}
        assert "llava" in names
        assert "llama3.2-vision" in names

    def test_matches_embedding_description(self) -> None:
        result = SearchOllamaCatalog().execute("embedding")
        names = [m.name for m in result]
        assert names == ["nomic-embed-text"]


class TestSearchCatalogNoMatch:
    def test_unknown_query_returns_empty_tuple(self) -> None:
        result = SearchOllamaCatalog().execute("definitely-not-a-model-xyz")
        assert result == ()
