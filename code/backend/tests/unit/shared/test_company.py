"""Unit tests for ``company_from_email`` — the FR-05 domain → company backstop.

It must map a real org domain to a readable name, but stay conservative: consumer mail
providers and job-board / ATS / scheduling relays return ``None`` (the domain is not a
reliable company signal there), so the backstop never invents a wrong company.
"""

import pytest

from shared.text.company import company_from_email


class TestCompanyFromEmail:
    @pytest.mark.parametrize(
        ("email", "expected"),
        [
            ("mszlosarek@exadel.com", "Exadel"),
            ("julia.kazmierczyk@alten.com", "Alten"),
            ("a.wrzesinski@rits.center", "Rits"),
            ("ria@goldbridgegroup.com", "Goldbridgegroup"),
            ("hr@acme-corp.io", "Acme Corp"),
            ("talent@careers.acme-corp.io", "Acme Corp"),
            ("x@team.acme.co.uk", "Acme"),
            # A leading bulk-mail subdomain is stripped to the org root.
            ("promo@messaging.logitech.com", "Logitech"),
            ("noreply@notify.bigco.com", "Bigco"),
        ],
    )
    def test_maps_org_domain_to_company(self, email: str, expected: str) -> None:
        assert company_from_email(email) == expected

    @pytest.mark.parametrize(
        "email",
        [
            "me@gmail.com",
            "me@outlook.com",
            "me@proton.me",
            "me@wp.pl",
            "me@yahoo.co.uk",
        ],
    )
    def test_consumer_providers_return_none(self, email: str) -> None:
        assert company_from_email(email) is None

    @pytest.mark.parametrize(
        "email",
        [
            "no-reply@greenhouse.io",
            "x@us.greenhouse-mail.io",
            "x@hire.lever.co",
            "noreply@techtree.dev",
            "system@konto.erecruiter.pl",
            "x@zoom.us",
            "hello@cal.com",
            "jobs@hello.justjoin.it",
            "x@notifications.workday.com",
        ],
    )
    def test_platform_relays_return_none(self, email: str) -> None:
        assert company_from_email(email) is None

    @pytest.mark.parametrize(
        "email",
        [None, "", "   ", "notanemail", "no-at-sign", "@nolocal.com", "x@nodot"],
    )
    def test_invalid_input_returns_none(self, email: str | None) -> None:
        assert company_from_email(email) is None
