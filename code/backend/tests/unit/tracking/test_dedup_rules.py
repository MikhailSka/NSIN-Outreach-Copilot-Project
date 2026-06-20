"""Unit tests for the FR-11 duplicate-detection domain rules.

Pure functions, no I/O: ``normalize_email`` (the strong-key normalizer used before
``ContactRepository.get_by_email``) and ``name_similarity`` (the 0..1 fuzzy score
that gates the advisory "possible duplicate" suggestion).

Production module — does not exist yet (RED phase):
    ``features.tracking.domain.rules.normalize_email`` / ``name_similarity``.
"""

from features.tracking.domain.rules import name_similarity, normalize_email

# ---------------------------------------------------------------------------
# normalize_email — trim + lowercase
# ---------------------------------------------------------------------------


class TestNormalizeEmail:
    def test_lowercases(self) -> None:
        assert normalize_email("Rec@Agency.COM") == "rec@agency.com"

    def test_trims_surrounding_whitespace(self) -> None:
        assert normalize_email("  rec@agency.com  ") == "rec@agency.com"

    def test_trims_and_lowercases_together(self) -> None:
        assert normalize_email("\t Rec@Agency.Com \n") == "rec@agency.com"

    def test_already_normalized_is_unchanged(self) -> None:
        assert normalize_email("rec@agency.com") == "rec@agency.com"


# ---------------------------------------------------------------------------
# name_similarity — difflib SequenceMatcher on normalized names, 0..1
# ---------------------------------------------------------------------------


class TestNameSimilarity:
    def test_identical_names_score_1(self) -> None:
        assert name_similarity("Alice Recruiter", "Alice Recruiter") == 1.0

    def test_identical_after_normalization_score_1(self) -> None:
        # Case + surrounding whitespace must not lower the score.
        assert name_similarity("  Alice Recruiter ", "alice recruiter") == 1.0

    def test_very_different_names_score_low(self) -> None:
        assert name_similarity("Alice Recruiter", "Zygmunt Brzęczyszczykiewicz") < 0.5

    def test_near_identical_names_score_high(self) -> None:
        # One-character typo — should clear the 0.8 advisory threshold.
        assert name_similarity("Alice Recruiter", "Alise Recruiter") >= 0.8

    def test_first_falsy_returns_zero(self) -> None:
        assert name_similarity(None, "Alice Recruiter") == 0.0

    def test_second_falsy_returns_zero(self) -> None:
        assert name_similarity("Alice Recruiter", None) == 0.0

    def test_empty_string_returns_zero(self) -> None:
        assert name_similarity("", "Alice Recruiter") == 0.0

    def test_both_none_returns_zero(self) -> None:
        assert name_similarity(None, None) == 0.0

    def test_score_is_between_0_and_1(self) -> None:
        score = name_similarity("Globex Talent", "Globex Talant")
        assert 0.0 <= score <= 1.0
