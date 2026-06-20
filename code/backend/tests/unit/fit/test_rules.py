"""Unit tests for FR-08 pure domain rules (features/fit/domain/rules.py).

All functions under test are PURE and deterministic — no I/O, no side effects.
Tests drive the rules module that does NOT exist yet (RED phase).

Rules under test:
- compute_goal_fit  — returns (FlagVerdict, FlagSeverity, str) or None
- compute_profile_gaps  — returns list[str] of unmatched requirement strings
- compute_low_confidence  — returns list[str] of field names below threshold
- compute_ambiguity  — returns bool (True when two distinct orgs, not-agency)
- build_flags  — assembles the full Flag list from a FitContext
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.fit.domain.models import FitContext, Flag
from features.fit.domain.rules import (
    build_flags,
    compute_ambiguity,
    compute_goal_fit,
    compute_low_confidence,
    compute_profile_gaps,
)
from shared.db.enums import FlagSeverity, FlagType, FlagVerdict

CONV_ID = uuid4()


# ---------------------------------------------------------------------------
# compute_goal_fit
# ---------------------------------------------------------------------------


class TestComputeGoalFit:
    def test_returns_none_when_role_title_is_none(self) -> None:
        result = compute_goal_fit(
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title=None,
        )
        assert result is None

    def test_returns_none_when_role_title_is_empty_string(self) -> None:
        result = compute_goal_fit(
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="",
        )
        assert result is None

    def test_exact_target_match_returns_on_target(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Solution Architect",
        )
        assert verdict == FlagVerdict.on_target

    def test_exact_target_match_severity_is_info(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Solution Architect",
        )
        assert severity == FlagSeverity.info

    def test_target_substring_in_role_title_matches_on_target(self) -> None:
        """Target 'architect' is a substring of 'Cloud Architect' → on_target."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Cloud Architect",
        )
        assert verdict == FlagVerdict.on_target

    def test_role_title_substring_in_target_matches_on_target(self) -> None:
        """role_title 'Architect' is a substring of target 'Cloud Architect' → on_target."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Cloud Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Architect",
        )
        assert verdict == FlagVerdict.on_target

    def test_case_insensitive_match(self) -> None:
        """Comparison is case-insensitive: 'SOLUTION ARCHITECT' matches 'solution architect'."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["solution architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="SOLUTION ARCHITECT",
        )
        assert verdict == FlagVerdict.on_target

    def test_solution_engineer_vs_solution_architect_returns_below_target(self) -> None:
        """'Solution Engineer' does not contain 'Solution Architect' as substring
        and 'Solution Architect' does not appear in 'Solution Engineer' → below_target
        when allow_strategic_exceptions=True."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Solution Engineer",
        )
        assert verdict == FlagVerdict.below_target

    def test_below_target_severity_is_info_when_strategic_exceptions_allowed(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Solution Engineer",
        )
        assert severity == FlagSeverity.info

    def test_no_match_and_strategic_exceptions_false_returns_off_target(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=False,
            role_title="Solution Engineer",
        )
        assert verdict == FlagVerdict.off_target

    def test_off_target_severity_is_warn(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=False,
            role_title="Solution Engineer",
        )
        assert severity == FlagSeverity.warn

    def test_avoid_role_match_returns_off_target(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=["Sales"],
            allow_strategic_exceptions=True,
            role_title="Sales Engineer",
        )
        assert verdict == FlagVerdict.off_target

    def test_avoid_role_match_severity_is_warn(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Solution Architect"],
            avoid_roles=["Sales"],
            allow_strategic_exceptions=True,
            role_title="Sales Engineer",
        )
        assert severity == FlagSeverity.warn

    def test_avoid_role_case_insensitive(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=[],
            avoid_roles=["SALES"],
            allow_strategic_exceptions=True,
            role_title="sales engineer",
        )
        assert verdict == FlagVerdict.off_target

    def test_target_takes_priority_over_avoid_when_both_match(self) -> None:
        """If the role matches a target AND an avoid, the target takes priority → on_target."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=["Engineer"],
            avoid_roles=["Sales"],
            allow_strategic_exceptions=True,
            role_title="Sales Engineer",
        )
        assert verdict == FlagVerdict.on_target

    def test_returns_message_string(self) -> None:
        result = compute_goal_fit(
            target_roles=["Solution Architect"],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Solution Architect",
        )
        assert result is not None
        verdict, severity, msg = result
        assert isinstance(msg, str)
        assert len(msg) > 0

    def test_empty_target_and_avoid_no_match_below_target_with_exceptions(self) -> None:
        """No targets, no avoids, non-empty role → below_target when exceptions allowed."""
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=[],
            avoid_roles=[],
            allow_strategic_exceptions=True,
            role_title="Any Role",
        )
        assert verdict == FlagVerdict.below_target

    def test_empty_target_and_avoid_no_match_off_target_without_exceptions(self) -> None:
        verdict, severity, msg = compute_goal_fit(  # type: ignore[misc]
            target_roles=[],
            avoid_roles=[],
            allow_strategic_exceptions=False,
            role_title="Any Role",
        )
        assert verdict == FlagVerdict.off_target


# ---------------------------------------------------------------------------
# compute_profile_gaps
# ---------------------------------------------------------------------------


class TestComputeProfileGaps:
    def test_requirement_absent_from_profile_is_a_gap(self) -> None:
        gaps = compute_profile_gaps(
            position_requirements=["Kubernetes"],
            profile_text="I have experience with Docker and Python.",
        )
        assert "Kubernetes" in gaps

    def test_requirement_word_present_in_profile_is_not_a_gap(self) -> None:
        gaps = compute_profile_gaps(
            position_requirements=["Python"],
            profile_text="I have 5 years of Python backend experience.",
        )
        assert "Python" not in gaps

    def test_empty_profile_text_makes_all_requirements_gaps(self) -> None:
        reqs = ["Python", "FastAPI", "Kubernetes"]
        gaps = compute_profile_gaps(
            position_requirements=reqs,
            profile_text="",
        )
        assert set(gaps) == set(reqs)

    def test_none_profile_text_makes_all_requirements_gaps(self) -> None:
        reqs = ["Python", "FastAPI"]
        gaps = compute_profile_gaps(
            position_requirements=reqs,
            profile_text=None,
        )
        assert set(gaps) == set(reqs)

    def test_empty_requirements_returns_empty_gaps(self) -> None:
        gaps = compute_profile_gaps(
            position_requirements=[],
            profile_text="Python developer with FastAPI experience.",
        )
        assert gaps == []

    def test_partial_match_only_long_words_count(self) -> None:
        """Words of 3 chars or fewer are ignored (too generic: 'at', 'AWS', etc.)."""
        # 'AWS' is 3 chars → should NOT count as a match.
        gaps = compute_profile_gaps(
            position_requirements=["AWS"],
            profile_text="aws experience here",
        )
        # 'aws' is exactly 3 chars → treated as too short → requirement is still a gap
        assert "AWS" in gaps

    def test_case_insensitive_matching(self) -> None:
        """Profile text matching is case-insensitive for words > 3 chars."""
        gaps = compute_profile_gaps(
            position_requirements=["FastAPI"],
            profile_text="I built services with FASTAPI and SQLAlchemy.",
        )
        assert "FastAPI" not in gaps

    def test_multiple_requirements_partial_match(self) -> None:
        gaps = compute_profile_gaps(
            position_requirements=["Python", "Kubernetes", "FastAPI"],
            profile_text="Python developer familiar with FastAPI.",
        )
        assert "Python" not in gaps
        assert "FastAPI" not in gaps
        assert "Kubernetes" in gaps


# ---------------------------------------------------------------------------
# compute_low_confidence
# ---------------------------------------------------------------------------


class TestComputeLowConfidence:
    def test_fields_below_threshold_are_returned(self) -> None:
        low = compute_low_confidence({"role_title": 0.3, "compensation": 0.9})
        assert "role_title" in low

    def test_fields_above_threshold_are_not_returned(self) -> None:
        low = compute_low_confidence({"role_title": 0.3, "compensation": 0.9})
        assert "compensation" not in low

    def test_field_exactly_at_threshold_is_not_returned(self) -> None:
        """Threshold is strict < 0.5, so 0.5 is NOT low-confidence."""
        low = compute_low_confidence({"role_title": 0.5})
        assert "role_title" not in low

    def test_empty_confidence_dict_returns_empty_list(self) -> None:
        assert compute_low_confidence({}) == []

    def test_all_low_returns_all_fields(self) -> None:
        fields = {"a": 0.1, "b": 0.2, "c": 0.4}
        low = compute_low_confidence(fields)
        assert set(low) == {"a", "b", "c"}

    def test_custom_threshold(self) -> None:
        low = compute_low_confidence({"a": 0.6, "b": 0.8}, threshold=0.7)
        assert "a" in low
        assert "b" not in low

    def test_zero_confidence_is_low(self) -> None:
        low = compute_low_confidence({"role_title": 0.0})
        assert "role_title" in low


# ---------------------------------------------------------------------------
# compute_ambiguity
# ---------------------------------------------------------------------------


class TestComputeAmbiguity:
    def test_two_distinct_companies_not_agency_is_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=False,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        assert result is True

    def test_agency_flag_true_is_not_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=True,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        assert result is False

    def test_same_company_both_fields_is_not_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=False,
            hiring_company="Acme",
            recruiter_company="Acme",
        )
        assert result is False

    def test_one_company_none_is_not_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=False,
            hiring_company="Acme",
            recruiter_company=None,
        )
        assert result is False

    def test_both_companies_none_is_not_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=False,
            hiring_company=None,
            recruiter_company=None,
        )
        assert result is False

    def test_recruiter_company_none_only_is_not_ambiguous(self) -> None:
        result = compute_ambiguity(
            is_via_agency=False,
            hiring_company=None,
            recruiter_company="RecruiterCo",
        )
        assert result is False


# ---------------------------------------------------------------------------
# build_flags
# ---------------------------------------------------------------------------


class TestBuildFlags:
    def test_goal_fit_flag_created_when_role_title_present(self) -> None:
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        flags = build_flags(CONV_ID, ctx)
        types = [f.type for f in flags]
        assert FlagType.goal_fit in types

    def test_no_goal_fit_flag_when_role_title_absent(self) -> None:
        ctx = FitContext(target_roles=["Solution Architect"], role_title=None)
        flags = build_flags(CONV_ID, ctx)
        types = [f.type for f in flags]
        assert FlagType.goal_fit not in types

    def test_goal_fit_flag_carries_verdict(self) -> None:
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        flags = build_flags(CONV_ID, ctx)
        gf = next(f for f in flags if f.type == FlagType.goal_fit)
        assert gf.verdict is not None

    def test_goal_fit_flag_target_is_role_title(self) -> None:
        ctx = FitContext(
            target_roles=["Architect"],
            role_title="Cloud Architect",
        )
        flags = build_flags(CONV_ID, ctx)
        gf = next(f for f in flags if f.type == FlagType.goal_fit)
        assert gf.target == "Cloud Architect"

    def test_profile_gap_flag_per_missing_requirement(self) -> None:
        ctx = FitContext(
            position_requirements=["Kubernetes", "Python"],
            profile_text="Python developer.",
        )
        flags = build_flags(CONV_ID, ctx)
        gap_flags = [f for f in flags if f.type == FlagType.profile_gap]
        # Only Kubernetes is missing.
        assert len(gap_flags) == 1
        assert gap_flags[0].target == "Kubernetes"

    def test_profile_gap_flag_severity_is_info(self) -> None:
        ctx = FitContext(
            position_requirements=["Kubernetes"],
            profile_text="",
        )
        flags = build_flags(CONV_ID, ctx)
        gap_flag = next(f for f in flags if f.type == FlagType.profile_gap)
        assert gap_flag.severity == FlagSeverity.info

    def test_low_confidence_flag_per_low_field(self) -> None:
        ctx = FitContext(
            field_confidence={"role_title": 0.3, "compensation": 0.9},
        )
        flags = build_flags(CONV_ID, ctx)
        lc_flags = [f for f in flags if f.type == FlagType.low_confidence]
        assert len(lc_flags) == 1
        assert lc_flags[0].target == "role_title"

    def test_ambiguous_flag_created_for_two_distinct_companies_not_agency(self) -> None:
        ctx = FitContext(
            is_via_agency=False,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        flags = build_flags(CONV_ID, ctx)
        types = [f.type for f in flags]
        assert FlagType.ambiguous in types

    def test_ambiguous_flag_severity_is_warn(self) -> None:
        ctx = FitContext(
            is_via_agency=False,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        flags = build_flags(CONV_ID, ctx)
        amb = next(f for f in flags if f.type == FlagType.ambiguous)
        assert amb.severity == FlagSeverity.warn

    def test_no_ambiguous_flag_when_agency(self) -> None:
        ctx = FitContext(
            is_via_agency=True,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        flags = build_flags(CONV_ID, ctx)
        types = [f.type for f in flags]
        assert FlagType.ambiguous not in types

    def test_all_flags_have_correct_conversation_id(self) -> None:
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
            position_requirements=["Kubernetes"],
            profile_text="",
            field_confidence={"role_title": 0.2},
            is_via_agency=False,
            hiring_company="ClientCo",
            recruiter_company="RecruiterCo",
        )
        flags = build_flags(CONV_ID, ctx)
        assert all(f.conversation_id == CONV_ID for f in flags)

    def test_all_flags_are_not_dismissed_by_default(self) -> None:
        ctx = FitContext(
            target_roles=["Architect"],
            role_title="Solutions Architect",
        )
        flags = build_flags(CONV_ID, ctx)
        assert all(f.dismissed is False for f in flags)

    def test_no_flags_on_minimal_context(self) -> None:
        """A minimal context with no role_title, no reqs, no confidence, no ambiguity
        → no flags at all."""
        ctx = FitContext()
        flags = build_flags(CONV_ID, ctx)
        assert flags == []

    def test_flags_are_flag_instances(self) -> None:
        ctx = FitContext(
            target_roles=["Architect"],
            role_title="Architect",
        )
        flags = build_flags(CONV_ID, ctx)
        assert all(isinstance(f, Flag) for f in flags)
