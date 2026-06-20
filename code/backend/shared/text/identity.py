"""Opportunity identity + matching to de-duplicate split conversations (FR-11).

The same opportunity often arrives as SEPARATE Gmail threads from DIFFERENT senders — a
recruiter's personal address plus the ATS notification (e.g. an ALTEN role that also
pings from erecruiter.pl), or two messages from one hiring platform (techtree.dev) about
the same company. Exact-email matching (``CaptureMessage``) cannot unite those, so after
a conversation is analysed we compare EXTRACTED identities and merge a confident match.

The rule is deliberately conservative — it errs toward keeping two conversations apart:
a COMPANY must match (across hiring / recruiter / sender-domain), AND a corroborating tie
must hold (same role, same recruiter, or same sender domain), AND the stated roles must
be COMPATIBLE. Two clearly-different roles at the same company are never merged, so a busy
recruiter's two distinct openings stay distinct.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from shared.text.company import company_from_email

# Legal-form / marketing words that say nothing about company identity; dropped so
# "ALTEN Polska" and "ALTEN" — or "Acme Corp" and "Acme" — compare equal.
_COMPANY_STOPWORDS = frozenset(
    {
        "the", "inc", "incorporated", "llc", "ltd", "limited", "gmbh", "ag", "sa",
        "plc", "co", "corp", "corporation", "company", "group", "holding", "holdings",
        "technologies", "technology", "tech", "software", "solutions", "labs", "lab",
        "global", "international", "polska", "poland", "polski", "sp", "zoo", "spzoo",
        "ou", "oy", "bv", "nv", "srl", "sarl", "ab", "as", "spa",
    }
)

# A trailing TLD on a domain-shaped name (wonderful.ai -> wonderful).
_TLD_RE = re.compile(r"\.(ai|com|io|co|net|org|dev|app|tech|pl|de|uk|eu|us)\b")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_company(name: str | None) -> str:
    """A tight comparison key for a company name (``""`` when empty/all-stopwords).

    Lowercases, strips a domain TLD, drops legal-form/marketing stopwords, and joins the
    remaining tokens: ``"Wonderful.ai"`` and ``"Wonderful"`` -> ``"wonderful"``;
    ``"ALTEN Polska"`` and ``"ALTEN"`` -> ``"alten"``.
    """
    if not name:
        return ""
    s = _TLD_RE.sub(" ", name.lower().strip())
    tokens = [t for t in _NON_ALNUM.split(s) if t and t not in _COMPANY_STOPWORDS]
    return "".join(tokens)


def _role_tokens(title: str | None) -> frozenset[str]:
    if not title:
        return frozenset()
    return frozenset(t for t in _NON_ALNUM.split(title.lower()) if t)


def roles_compatible(a: str | None, b: str | None) -> bool:
    """True when two role titles plausibly name the SAME role.

    Both empty is incompatible (no signal). Otherwise their token sets must be equal or
    one a subset of the other (``"Forward Deployed Engineer"`` ⊆ ``"Forward Deployed
    Engineer (FDE)"``), so trivial wording differences still match while two distinct
    titles ("Backend Engineer" vs "Data Scientist") do not.
    """
    ta, tb = _role_tokens(a), _role_tokens(b)
    if not ta or not tb:
        return False
    return ta <= tb or tb <= ta


def _names_match(a: str, b: str) -> bool:
    ta, tb = _role_tokens(a), _role_tokens(b)
    if not ta or not tb:
        return False
    return ta <= tb or tb <= ta


def email_domain(email: str | None) -> str:
    """The lowercased domain of an address (``""`` when absent/malformed)."""
    if not email or "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower().strip(".")


def normalize_url(url: str | None) -> str:
    """A comparison key for a link: scheme/query/fragment/trailing-slash stripped."""
    if not url:
        return ""
    u = re.sub(r"^https?://", "", url.strip().lower())
    return u.split("?")[0].split("#")[0].rstrip("/")


@dataclass(frozen=True, slots=True)
class OpportunityIdentity:
    """The identity signals compared to decide whether two conversations are one
    opportunity. ``companies`` is the set of normalized company keys drawn from the
    hiring company, the recruiter company, AND the sender's email domain, so a match on
    ANY of them counts."""

    companies: frozenset[str]
    role: str
    recruiter_name: str
    job_url: str
    sender_domain: str


def build_identity(
    *,
    hiring_company: str | None,
    recruiter_company: str | None,
    contact_email: str | None,
    role_title: str | None,
    recruiter_name: str | None,
    job_url: str | None,
) -> OpportunityIdentity:
    """Assemble an :class:`OpportunityIdentity` from a conversation's extraction + contact."""
    companies = {
        normalize_company(hiring_company),
        normalize_company(recruiter_company),
        normalize_company(company_from_email(contact_email)),
    }
    companies.discard("")
    return OpportunityIdentity(
        companies=frozenset(companies),
        role=role_title or "",
        recruiter_name=recruiter_name or "",
        job_url=normalize_url(job_url),
        sender_domain=email_domain(contact_email),
    )


def is_same_opportunity(a: OpportunityIdentity, b: OpportunityIdentity) -> bool:
    """Whether two identities name the SAME opportunity (conservative — see module doc).

    Order of decision:
    1. The same job link is decisive.
    2. Otherwise a COMPANY must match (any normalized company in common). With no shared
       company the two are never merged.
    3. Two clearly-DIFFERENT stated roles at that company are NOT the same opportunity
       (the safety guard against merging a recruiter's distinct openings).
    4. With a shared company and compatible roles, a corroborating tie confirms the
       match: the same role, the same recruiter name, or the same sender domain.
    """
    if a.job_url and a.job_url == b.job_url:
        return True
    if not (a.companies & b.companies):
        return False
    # Both roles stated but incompatible → different openings at the same company.
    if a.role and b.role and not roles_compatible(a.role, b.role):
        return False
    if a.role and b.role and roles_compatible(a.role, b.role):
        return True
    if (
        a.recruiter_name
        and b.recruiter_name
        and _names_match(a.recruiter_name, b.recruiter_name)
    ):
        return True
    if a.sender_domain and a.sender_domain == b.sender_domain:
        return True
    return False
