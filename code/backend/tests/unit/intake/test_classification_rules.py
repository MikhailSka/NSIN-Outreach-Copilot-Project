"""Unit tests for the FR-04 relevance-gate rule ``should_include``.

Precision-tightened gate: a message enters the pipeline when it is recruitment, OR when
the classifier is GENUINELY UNCERTAIN — category ``other`` with confidence strictly below
threshold. A specific noise bucket (job_alert / survey / invoice / marketplace /
newsletter / sales / personal), or a *confident* ``other``, is excluded regardless of
confidence. The recall valve rescues only the truly-ambiguous "is a person reaching out?"
case, so a weak model labelling a product ad ``sales`` no longer waves it through.
"""

import pytest

from features.intake.domain.models import ClassificationResult
from features.intake.domain.rules import should_include
from shared.db.enums import MessageCategory

# Every specific (non-``other``) bucket the gate must hard-exclude when not recruitment.
_NOISE_CATEGORIES = [
    MessageCategory.job_alert,
    MessageCategory.survey,
    MessageCategory.invoice,
    MessageCategory.marketplace,
    MessageCategory.newsletter,
    MessageCategory.sales,
    MessageCategory.personal,
]


def _result(**overrides: object) -> ClassificationResult:
    base: dict = {
        "is_recruitment": True,
        "category": MessageCategory.recruitment,
        "confidence": 0.9,
        "classified_by": "llm",
    }
    base.update(overrides)
    return ClassificationResult(**base)  # type: ignore[arg-type]


class TestShouldIncludeRecruitment:
    def test_recruitment_high_confidence_is_included(self) -> None:
        result = _result(is_recruitment=True, confidence=0.95)
        assert should_include(result) is True

    def test_recruitment_low_confidence_is_included(self) -> None:
        # Recruitment always wins regardless of confidence.
        result = _result(is_recruitment=True, confidence=0.1)
        assert should_include(result) is True


class TestShouldIncludeAmbiguousOther:
    """Only category ``other`` gets the low-confidence recall rescue."""

    def test_other_low_confidence_is_included(self) -> None:
        # Recall bias: genuinely uncertain (< threshold) → include for human review.
        result = _result(
            is_recruitment=False, category=MessageCategory.other, confidence=0.4
        )
        assert should_include(result) is True

    def test_other_at_threshold_is_excluded(self) -> None:
        # Strictly-below-threshold is the uncertain band; exactly-at threshold is not.
        result = _result(
            is_recruitment=False, category=MessageCategory.other, confidence=0.6
        )
        assert should_include(result) is False

    def test_confident_other_is_excluded(self) -> None:
        # A confident "other" non-recruitment verdict is trusted, not rescued.
        result = _result(
            is_recruitment=False, category=MessageCategory.other, confidence=0.95
        )
        assert should_include(result) is False

    def test_custom_threshold_widens_uncertain_band(self) -> None:
        result = _result(
            is_recruitment=False, category=MessageCategory.other, confidence=0.7
        )
        # Default threshold 0.6 → excluded; a stricter 0.8 threshold → included.
        assert should_include(result) is False
        assert should_include(result, threshold=0.8) is True


class TestShouldIncludeNoiseBucketsAlwaysExcluded:
    """Every specific noise bucket is excluded regardless of confidence — the recall
    valve rescues ONLY genuinely-ambiguous ``other``, never a bucket the model already
    chose. This is the precision fix: a product ad → ``sales``, a digest → ``newsletter``,
    a Zoom/Cal notification → ``other`` (confident), a job-alert, a survey, etc. no longer
    slip in on a weak model's low confidence.
    """

    @pytest.mark.parametrize("category", _NOISE_CATEGORIES)
    def test_low_confidence_noise_bucket_excluded(
        self, category: MessageCategory
    ) -> None:
        # The old recall bias rescued ANY low-confidence message; it must no longer
        # rescue a message the model placed in a specific noise bucket.
        result = _result(is_recruitment=False, category=category, confidence=0.2)
        assert should_include(result) is False

    @pytest.mark.parametrize("category", _NOISE_CATEGORIES)
    def test_high_confidence_noise_bucket_excluded(
        self, category: MessageCategory
    ) -> None:
        result = _result(is_recruitment=False, category=category, confidence=0.95)
        assert should_include(result) is False

    def test_noise_label_but_recruitment_true_is_included(self) -> None:
        # Defensive: if the model flags recruitment True, it wins (the exclusion only
        # fires for a non-recruitment verdict).
        result = _result(
            is_recruitment=True, category=MessageCategory.job_alert, confidence=0.9
        )
        assert should_include(result) is True


class TestShouldIncludeUnavailableDefault:
    def test_unavailable_classifier_default_is_included(self) -> None:
        # The error-path default (is_recruitment=True) is always included.
        result = _result(
            is_recruitment=True,
            category=MessageCategory.other,
            confidence=0.0,
            classified_by="unavailable",
        )
        assert should_include(result) is True
