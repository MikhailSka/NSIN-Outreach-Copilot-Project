"""Unit tests for opportunity-identity matching (FR-11 split-conversation merge).

Covers the two real split cases from the mailbox (Wonderful.ai across two techtree.dev
senders; an ALTEN role across the recruiter's address + the erecruiter.pl ATS) and the
safety guard that keeps two DIFFERENT roles at the same company apart.
"""

import pytest

from shared.text.identity import (
    OpportunityIdentity,
    build_identity,
    is_same_opportunity,
    normalize_company,
    roles_compatible,
)


def _id(
    *,
    hiring: str | None = None,
    recruiter: str | None = None,
    email: str | None = None,
    role: str | None = None,
    name: str | None = None,
    url: str | None = None,
) -> OpportunityIdentity:
    return build_identity(
        hiring_company=hiring,
        recruiter_company=recruiter,
        contact_email=email,
        role_title=role,
        recruiter_name=name,
        job_url=url,
    )


class TestNormalizeCompany:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Wonderful.ai", "wonderful"),
            ("Wonderful", "wonderful"),
            ("ALTEN Polska", "alten"),
            ("ALTEN", "alten"),
            ("Acme Corp", "acme"),
            ("Acme", "acme"),
            ("Globex Technologies Ltd", "globex"),
            (None, ""),
            ("", ""),
        ],
    )
    def test_normalizes_to_comparison_key(self, name: str | None, expected: str) -> None:
        assert normalize_company(name) == expected


class TestRolesCompatible:
    def test_subset_is_compatible(self) -> None:
        assert (
            roles_compatible(
                "Forward Deployed Engineer", "Forward Deployed Engineer (FDE)"
            )
            is True
        )

    def test_identical_is_compatible(self) -> None:
        assert roles_compatible("Architekt", "Architekt") is True

    def test_distinct_roles_incompatible(self) -> None:
        assert roles_compatible("Backend Engineer", "Data Scientist") is False

    def test_empty_is_incompatible(self) -> None:
        assert roles_compatible(None, "Engineer") is False


class TestIsSameOpportunity:
    def test_wonderful_split_across_techtree_senders_merges(self) -> None:
        # Same company (from the body) + same sender domain (techtree.dev); one role null.
        a = _id(
            hiring="Wonderful.ai",
            role="Forward Deployed Engineer",
            email="noreply@techtree.dev",
        )
        b = _id(hiring="Wonderful", role=None, email="mac@techtree.dev")
        assert is_same_opportunity(a, b) is True

    def test_alten_split_across_company_and_ats_merges(self) -> None:
        # Company matches on "alten" (recruiter org / sender domain vs the ATS's hiring
        # mislabel) + the same role "Architekt".
        a = _id(
            hiring="Bank Millennium",
            recruiter="ALTEN",
            role="Architekt",
            email="julia.kazmierczyk@alten.com",
        )
        b = _id(
            hiring="ALTEN Polska",
            role="Architekt",
            email="system@konto.erecruiter.pl",
        )
        assert is_same_opportunity(a, b) is True

    def test_different_roles_same_company_do_not_merge(self) -> None:
        a = _id(hiring="Acme", role="Backend Engineer", email="hr@acme.com")
        b = _id(hiring="Acme", role="Data Scientist", email="hr@acme.com")
        assert is_same_opportunity(a, b) is False

    def test_no_shared_company_does_not_merge(self) -> None:
        a = _id(hiring="Acme", role="Engineer", email="x@acme.com")
        b = _id(hiring="Globex", role="Engineer", email="y@globex.com")
        assert is_same_opportunity(a, b) is False

    def test_same_company_only_without_corroboration_does_not_merge(self) -> None:
        # Shared company but no role/name/domain tie — not enough to merge.
        a = _id(hiring="Acme", email="recruiter.a@gmail.com")
        b = _id(hiring="Acme", email="recruiter.b@outlook.com")
        assert is_same_opportunity(a, b) is False

    def test_same_company_and_recruiter_name_merges(self) -> None:
        a = _id(hiring="Acme", name="Jane Doe", email="jane@gmail.com")
        b = _id(hiring="Acme", name="Jane Doe", email="jane.doe@personal-site.test")
        assert is_same_opportunity(a, b) is True

    def test_same_job_url_is_decisive(self) -> None:
        a = _id(hiring="Acme", url="https://jobs.acme.com/123?ref=x")
        b = _id(hiring="Globex", url="https://jobs.acme.com/123")
        assert is_same_opportunity(a, b) is True
