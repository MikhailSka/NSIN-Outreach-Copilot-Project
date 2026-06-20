"""Unit tests for the Gmail body extraction + thread flattening (FR-02 / ADR-014).

These are the pure-function fixes for the data-quality bug where HTML emails were
stored as raw markup and threads had no history. They run without network — only the
parsing/transcript helpers on :class:`~shared.mail.adapters.gmail.GmailMail`.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime

from shared.mail.adapters.gmail import GmailMail


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode()


def _plain(text: str) -> dict:
    return {"mimeType": "text/plain", "body": {"data": _b64(text)}}


def _html(markup: str) -> dict:
    return {"mimeType": "text/html", "body": {"data": _b64(markup)}}


class TestExtractTextBody:
    def test_prefers_text_plain(self) -> None:
        payload = {
            "mimeType": "multipart/alternative",
            "parts": [_plain("Plain body wins"), _html("<p>HTML body</p>")],
        }
        assert GmailMail._extract_text_body(payload) == "Plain body wins"

    def test_converts_html_when_no_plain(self) -> None:
        payload = _html(
            "<html><head><style>.x{}</style></head><body>"
            "<h1>Hi</h1><p>We have a <b>Staff Engineer</b> role.</p>"
            "<script>track()</script><p>Best,<br>Anna &amp; team</p></body></html>"
        )
        text = GmailMail._extract_text_body(payload)
        assert "Staff Engineer role" in text
        assert "Anna & team" in text  # entity decoded
        assert "<" not in text and "track()" not in text  # tags + script gone

    def test_empty_when_no_decodable_content(self) -> None:
        assert GmailMail._extract_text_body({"mimeType": "text/plain"}) == ""

    def test_falls_through_empty_text_plain_to_html(self) -> None:
        # Some emails carry an empty/whitespace text/plain with content only in HTML.
        payload = {
            "mimeType": "multipart/alternative",
            "parts": [
                {"mimeType": "text/plain", "body": {"data": _b64("\r\n   \r\n")}},
                _html("<p>The real content lives here.</p>"),
            ],
        }
        assert GmailMail._extract_text_body(payload) == "The real content lives here."


class TestTrimReply:
    """Each decomposed message keeps only its OWN new content (quoted history cut)."""

    def test_cuts_english_gmail_quote(self) -> None:
        payload = _plain(
            "Thanks, tell me more!\n\n"
            "On Mon, Jun 9, 2026 at 10:00 AM Ria <ria@x.com> wrote:\n"
            "> Hi Mikhail,\n> we have a Staff Engineer role for you."
        )
        assert GmailMail._extract_text_body(payload) == "Thanks, tell me more!"

    def test_cuts_soft_wrapped_attribution(self) -> None:
        # Gmail's plain-text part soft-wraps the long "On <date> <name> <email> wrote:"
        # attribution at ~76 chars, so "wrote:" lands on the NEXT line. A single-line
        # match misses it (the `>` lines trim the quoted body but leave the orphaned
        # two-line header); the marker must still be cut as one unit.
        payload = _plain(
            "Dzień dobry,\n\nczekam na oferty jutro.\n\nPozdrawiam,\nMikhail\n\n"
            "On Thu, Jun 11, 2026 at 4:31 PM Artur Wrzesiński <a.wrzesinski@rits.center>\n"
            "wrote:\n> Treść poprzedniej wiadomości…"
        )
        text = GmailMail._extract_text_body(payload)
        assert text == "Dzień dobry,\n\nczekam na oferty jutro.\n\nPozdrawiam,\nMikhail"
        assert "wrote" not in text and "Treść" not in text and "rits.center" not in text

    def test_cuts_polish_reply(self) -> None:
        payload = _plain(
            "Dzień dobry, dziękuję za informację!\n\n"
            "W dniu pon., 9 cze 2026 o 10:00 Ria <ria@x.com> napisał(a):\n"
            "> Treść poprzedniej wiadomości…"
        )
        text = GmailMail._extract_text_body(payload)
        assert text == "Dzień dobry, dziękuję za informację!"
        assert "Treść" not in text

    def test_cuts_outlook_header_block(self) -> None:
        # Outlook quotes the prior message with a "From:/Sent:/To:/Subject:" header
        # block and NO ">" prefix, so the `>`-quote and "On … wrote:" markers miss it
        # and the whole quoted reply survives. Cut at the From:/Sent: header.
        payload = _plain(
            "Dzień dobry,\nczekamy na feedback z ich strony.\n\n"
            "Z pozdrowieniami,\nArtur\n\n"
            "From: Mikhail Skarakhodau <me@gmail.com>\n"
            "Sent: Thursday, June 11, 2026 7:09 PM\n"
            "To: Artur <a@rits.center>\n"
            "Subject: Re: offer\n\n"
            "Dobry wieczór, czekam na oferty jutro. Pozdrawiam, Mikhail"
        )
        text = GmailMail._extract_text_body(payload)
        assert text == "Dzień dobry,\nczekamy na feedback z ich strony.\n\nZ pozdrowieniami,\nArtur"
        assert "From:" not in text and "czekam na oferty" not in text

    def test_cuts_outlook_polish_header_block(self) -> None:
        payload = _plain(
            "Cześć, w załączeniu szczegóły.\n\n"
            "Od: Mikhail <me@gmail.com>\n"
            "Wysłano: piątek, 12 czerwca 2026\n"
            "Do: Rekruter <r@x.com>\n"
            "Temat: Re: rola\n\n"
            "Moja poprzednia wiadomość, której nie chcemy duplikować."
        )
        text = GmailMail._extract_text_body(payload)
        assert text == "Cześć, w załączeniu szczegóły."
        assert "Od:" not in text and "poprzednia" not in text

    def test_drops_html_blockquote(self) -> None:
        payload = _html(
            "<div>My reply.</div>"
            '<blockquote class="gmail_quote">the whole quoted thread here</blockquote>'
        )
        text = GmailMail._extract_text_body(payload)
        assert "My reply." in text
        assert "quoted thread" not in text

    def test_keeps_a_first_message_intact(self) -> None:
        payload = _plain("Hi Mikhail, we have a role. Best, Ria")
        assert GmailMail._extract_text_body(payload) == "Hi Mikhail, we have a role. Best, Ria"


class TestThreadToRawThread:
    def test_decomposes_thread_with_directions(self) -> None:
        thread = {
            "id": "thread-1",
            "messages": [
                {
                    "id": "m1",
                    "internalDate": "1000000",
                    "payload": {
                        "mimeType": "text/plain",
                        "headers": [
                            {"name": "From", "value": "Anna <rec@globex.example>"},
                            {"name": "Subject", "value": "Staff Engineer role"},
                            {"name": "Date", "value": "Mon, 1 May 2026"},
                        ],
                        "body": {"data": _b64("Hi Mikhail, a role for you.")},
                    },
                },
                {
                    "id": "m2",
                    "internalDate": "2000000",
                    "payload": {
                        "mimeType": "text/plain",
                        "headers": [
                            {"name": "From", "value": "Mikhail <me@gmail.com>"},
                            {"name": "Date", "value": "Tue, 2 May 2026"},
                        ],
                        "body": {"data": _b64("Thanks, tell me more!")},
                    },
                },
            ],
        }

        raw = GmailMail._thread_to_raw_thread(thread, "me@gmail.com")

        assert raw.thread_id == "thread-1"  # dedup key = the thread
        assert raw.from_address == "rec@globex.example"  # counterparty (first inbound)
        assert raw.subject == "Staff Engineer role"
        # One decomposed message per email, each with its direction.
        assert [m.external_id for m in raw.messages] == ["m1", "m2"]
        assert raw.messages[0].direction == "inbound"  # from the recruiter
        assert raw.messages[0].body == "Hi Mikhail, a role for you."
        assert raw.messages[1].direction == "outbound"  # from me (matches account)
        assert raw.messages[1].body == "Thanks, tell me more!"
        # received_at is the NEWEST message's time (for ordering / the cursor).
        assert raw.received_at == datetime.fromtimestamp(2000000 / 1000, tz=UTC)
        assert "Hi Mikhail" in raw.preview  # preview for cheap triage
