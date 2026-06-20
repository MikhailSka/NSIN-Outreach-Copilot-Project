"""Best-effort company name from a sender's email domain (FR-05 extraction backstop).

When the model names no company at all, the address domain is a reliable last resort:
``mszlosarek@exadel.com`` is almost certainly from *Exadel*. This is deliberately
conservative — it returns ``None`` for consumer mail providers (a personal address says
nothing about a company) and for job-board / ATS / mail-relay platforms (where the
domain is the platform, not the hiring or recruiting org), so it never invents a wrong
company. No Public Suffix List dependency: a small heuristic covers the common cases.
"""

# Consumer mail providers — a personal address, never a company signal.
_FREE_PROVIDERS = frozenset(
    {
        "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
        "msn.com", "yahoo.com", "yahoo.co.uk", "ymail.com", "icloud.com", "me.com",
        "mac.com", "proton.me", "protonmail.com", "aol.com", "gmx.com", "gmx.de",
        "gmx.net", "yandex.com", "mail.ru", "mail.com", "zoho.com", "fastmail.com",
        "wp.pl", "o2.pl", "interia.pl", "onet.pl", "op.pl", "tlen.pl",
    }
)

# Job-board / ATS / scheduling / mail-relay platforms — the domain is the PLATFORM,
# not the hiring or recruiting company, so it is not a reliable company signal.
_PLATFORM_DOMAINS = frozenset(
    {
        "greenhouse.io", "greenhouse-mail.io", "lever.co", "hire.lever.co",
        "myworkday.com", "workday.com", "smartrecruiters.com", "icims.com",
        "ashbyhq.com", "teamtailor.com", "recruitee.com", "bamboohr.com",
        "jobvite.com", "breezy.hr", "workable.com", "erecruiter.pl", "erecruiter.net",
        "techtree.dev", "embark.email", "zoom.us", "cal.com", "calendly.com",
        "linkedin.com", "indeed.com", "glassdoor.com", "justjoin.it",
        "nofluffjobs.com", "pracuj.pl", "theprotocol.it", "rocketjobs.pl",
    }
)

# Subdomains a bulk mailer prepends; strip to reach the org root (messaging.x.com -> x.com).
_MAIL_SUBDOMAINS = frozenset(
    {"messaging", "email", "mail", "mailer", "e", "em", "news", "go", "click", "send",
     "notifications", "notify", "info", "no-reply", "noreply", "reply", "t", "smtp"}
)

# Two-part public suffixes (acme.co.uk -> step back past "co").
_TWO_PART_TLDS = frozenset({"co", "com", "org", "net", "gov", "ac", "edu"})


def _suffix_match(domain: str, suffixes: frozenset[str]) -> bool:
    """True when ``domain`` equals or is a subdomain of any listed suffix."""
    return any(domain == s or domain.endswith(f".{s}") for s in suffixes)


def _humanize(label: str) -> str:
    """``acme-corp`` -> ``Acme Corp``; ``exadel`` -> ``Exadel``."""
    parts = [p for p in label.replace("_", "-").split("-") if p]
    return " ".join(p.capitalize() for p in parts) if parts else label


def company_from_email(email: str | None) -> str | None:
    """A best-effort company name from the address domain, or ``None``.

    Returns ``None`` for a missing/blank address, a consumer provider, or a known
    job-board / ATS / platform domain. Otherwise takes the registrable org label
    (``mszlosarek@exadel.com`` -> ``Exadel``, ``a@careers.acme-corp.io`` -> ``Acme
    Corp``), stripping a leading bulk-mail subdomain.
    """
    if not email or "@" not in email:
        return None
    local, _, domain = email.rpartition("@")
    if not local.strip():  # an empty local part ("@x.com") is not a real address
        return None
    domain = domain.strip().lower().strip(".")
    if "." not in domain:
        return None
    if _suffix_match(domain, _FREE_PROVIDERS) or _suffix_match(domain, _PLATFORM_DOMAINS):
        return None
    labels = [p for p in domain.split(".") if p]
    # Strip a leading bulk-mail subdomain: messaging.acme.com -> acme.com.
    if len(labels) > 2 and labels[0] in _MAIL_SUBDOMAINS:
        labels = labels[1:]
    # Org label = second-to-last; step back once more for a two-part suffix (co.uk).
    org = labels[-2]
    if len(labels) >= 3 and labels[-2] in _TWO_PART_TLDS:
        org = labels[-3]
    return _humanize(org) or None
