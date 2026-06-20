"""Gmail adapter for email auto-capture (FR-02 / ADR-007 — OAuth, READ-ONLY).

Implements :class:`~shared.mail.port.MailPort` against the Gmail API using a saved
OAuth token and the **read-only** scope ``gmail.readonly``. It NEVER modifies the
mailbox — no marking read, no deleting, no label changes (ADR-007 least privilege).

Cursor model: the cursor is the epoch-seconds ``internalDate`` of the newest message
ingested so far. ``poll`` lists messages with the Gmail query ``after:<epoch>`` (or,
on the first poll with no cursor, a recent window), fetches each with
``format="full"``, parses the ``From`` / ``Subject`` headers and decodes the
``text/plain`` body (base64url), and returns the ``RawMail`` list plus a NEW cursor =
the maximum ``internalDate`` seen (so the next poll resumes strictly after it).

Failure surfacing (FR-02 acceptance #3 / error scenarios): a missing token,
a ``RefreshError`` (expired/revoked), or an ``HttpError`` 401 is re-raised as a
:class:`~shared.errors.ProviderError` so the caller can prompt a re-auth — the
failure is never silent.

This adapter is intentionally NOT unit-tested against the network; the suite drives
``PollAndCapture`` with :class:`~shared.mail.adapters.fake.FakeMail`. The module is
kept import-clean and dependency-light so production wiring can construct it.
"""

from __future__ import annotations

import base64
import re
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr
from html import unescape
from html.parser import HTMLParser

from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from shared.errors import ProviderError
from shared.mail.port import RawMail, RawThread, RawThreadMessage

# Read-only scope only (ADR-007): the mailbox is never modified.
_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

# On the very first INCREMENTAL poll (no cursor, no backfill) we look back over a
# bounded recent window so a brand-new connection does not pull the entire mailbox.
# A count-based backfill (ADR-014) bypasses this and pulls the most-recent N instead.
_INITIAL_WINDOW = timedelta(days=7)

# Gmail caps ``messages.list`` at 500 ids per page; a larger backfill (e.g. 1000) is
# collected across pages via the ``nextPageToken``.
_MAX_PAGE_SIZE = 500

_AUTH_ERROR_MESSAGE = "Gmail authentication expired or missing; re-authenticate"

# Cap a stored body so a huge HTML newsletter doesn't bloat the DB or the classifier
# prompt. Per-message cap; the triage preview is capped tighter (cheap-model input).
_MAX_BODY_CHARS = 16000
_PREVIEW_MAX_CHARS = 3000

# Separates messages when a whole thread is flattened into one readable transcript.
_THREAD_SEPARATOR = "\n\n──────────\n\n"

# Any of these begins the **quoted previous message** in a reply (client attribution
# headers, the original-message separator, or a quote `>`); the body is cut at the
# earliest one so each decomposed message keeps only its own new content. Covers the
# common clients + languages seen in the mailbox (EN/PL/DE/FR/ES/IT).
#
# Flags: ``MULTILINE`` so ``^``/``$`` anchor per line; ``DOTALL`` so an attribution the
# plain-text mailer **soft-wraps** across lines is still matched as one marker — Gmail
# wraps the long "On <date> <name> <email> wrote:" header at ~76 chars, pushing
# "wrote:" onto the next line, which a single-line match would miss; ``IGNORECASE`` for
# client/locale variants. ``^[ \t]*`` (not ``^\s*``) keeps the match anchored to the
# marker's own line so the cut point is exactly that line, not a preceding blank one.
_M = re.MULTILINE | re.DOTALL | re.IGNORECASE
_REPLY_MARKERS = (
    re.compile(r"^[ \t]*On\b.{0,400}?\bwrote:[ \t]*$", _M),  # Gmail/Apple EN
    re.compile(r"^[ \t]*W dniu\b.{0,400}?(napisa[łl].{0,8}|pisze)[ \t]*:[ \t]*$", _M),  # PL
    re.compile(r"^[ \t]*Le\b.{0,400}?a écrit[ \t]*:[ \t]*$", _M),  # FR
    re.compile(r"^[ \t]*Am\b.{0,400}?schrieb\b.{0,120}?:[ \t]*$", _M),  # DE
    re.compile(r"^[ \t]*El\b.{0,400}?escribió[ \t]*:[ \t]*$", _M),  # ES
    re.compile(r"^[ \t]*Il\b.{0,400}?ha scritto[ \t]*:[ \t]*$", _M),  # IT
    # Outlook quotes the prior message with a header block and NO ">" prefix —
    # "From:\nSent:\nTo:\nSubject:" (EN) / "Od:\nWysłano:|Data:\nDo:\nTemat:" (PL).
    # Cut at the "From:"/"Od:" line that is immediately followed by the Sent/Date line.
    re.compile(r"^[ \t]*From:[^\n]{0,300}\n[ \t]*Sent:", re.MULTILINE),  # Outlook EN
    re.compile(r"^[ \t]*Od:[^\n]{0,300}\n[ \t]*(Wysłano|Data)", re.MULTILINE),  # Outlook PL
    re.compile(
        r"^[ \t]*-{2,}[ \t]*(Original Message|Forwarded message|Wiadomość)",
        re.MULTILINE | re.IGNORECASE,
    ),
    re.compile(r"^[ \t]*Begin forwarded message:[ \t]*$", re.MULTILINE | re.IGNORECASE),
    re.compile(r"^_{5,}[ \t]*$", re.MULTILINE),  # Outlook separator
    re.compile(r"^[ \t]*>", re.MULTILINE),  # a quoted line
)

# Tags whose text content is noise (never shown) and block tags that imply a line break.
# ``blockquote`` is Gmail's quoted-reply container — dropping it keeps only the
# message's own new text, not the whole thread re-quoted in every reply.
_HTML_SKIP_TAGS = frozenset(
    {"script", "style", "head", "title", "meta", "link", "blockquote"}
)
_HTML_BLOCK_TAGS = frozenset(
    {"br", "p", "div", "tr", "li", "ul", "ol", "table", "h1", "h2", "h3", "h4", "h5", "h6"}
)


class _HtmlToTextParser(HTMLParser):
    """Stdlib HTML→text converter (no third-party dependency).

    Drops ``<script>/<style>`` content, inserts newlines at block boundaries, and
    keeps visible text only — turning an HTML email into readable plain text the
    classifier and the conversation view can use.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in _HTML_SKIP_TAGS:
            self._skip_depth += 1
        elif tag in _HTML_BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _HTML_SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in _HTML_BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def get_text(self) -> str:
        return "".join(self._chunks)


class GmailMail:
    """Read-only Gmail implementation of ``MailPort`` (FR-02 / ADR-007 / ADR-013)."""

    def __init__(self, token_json: str) -> None:
        # The authorized-user token JSON (access + refresh token, client id/secret)
        # produced by the OAuth connect flow and stored in the settings row. The
        # embedded client lets the adapter refresh the access token unattended.
        self._token_json = token_json
        # The connected account's own address (cached); used to label each thread
        # message inbound ("from them") vs outbound ("from me").
        self._account_email: str | None = None

    async def poll(
        self, cursor: str | None, limit: int | None = None
    ) -> tuple[list[RawMail], str | None]:
        """Fetch messages and return them + a new cursor (ADR-014).

        ``limit is None`` → **incremental**: messages *after* ``cursor`` (or a recent
        window on the first poll). ``limit`` set → **backfill**: the most-recent
        ``limit`` messages regardless of ``cursor``. Network/auth errors are
        normalized to :class:`ProviderError` so the FR-02 re-auth prompt is surfaced;
        the mailbox is only ever read.
        """
        service = self._build_service()
        query = self._build_query(cursor, limit)
        try:
            ids = self._collect_message_ids(service, query=query, limit=limit)

            raws: list[RawMail] = []
            max_internal_ms = self._cursor_to_ms(cursor)
            for message_id in ids:
                full = (
                    service.users()
                    .messages()
                    .get(userId="me", id=message_id, format="full")
                    .execute()
                )
                raws.append(self._to_raw_mail(full))
                max_internal_ms = max(max_internal_ms, int(full.get("internalDate", 0)))
        except RefreshError as exc:
            raise ProviderError(_AUTH_ERROR_MESSAGE) from exc
        except HttpError as exc:
            if getattr(exc, "status_code", None) == 401 or "401" in str(exc):
                raise ProviderError(_AUTH_ERROR_MESSAGE) from exc
            raise ProviderError(f"Gmail poll failed: {exc}") from exc

        # New cursor = epoch SECONDS of the newest message seen (Gmail's
        # ``after:`` query is second-granular). Unchanged when nothing was fetched.
        new_cursor = str(max_internal_ms // 1000) if raws else cursor
        return raws, new_cursor

    async def fetch_page(
        self, page_token: str | None, page_size: int
    ) -> tuple[list[RawThread], str | None]:
        """Fetch one page of the most-recent **threads** + a next-page token (ADR-014).

        Used by the staged import's Stage 1 (Load), one page per request. Lists up to
        ``page_size`` messages newest-first, dedupes them down to their **threads**, and
        for each thread fetches the **whole conversation** (``threads.get``) and
        **decomposes** it into directioned messages — every message's sender/date plus
        its body converted from HTML to text, labelled inbound ("from them") or
        outbound ("from me") by comparing the sender to the connected account. So each
        :class:`RawThread` is a real conversation with history, ready to render as a
        chat. Read-only; auth failures normalize to :class:`ProviderError`.
        """
        service = self._build_service()
        try:
            account_email = self._get_account_email(service)
            listing = (
                service.users()
                .messages()
                .list(userId="me", maxResults=page_size, pageToken=page_token)
                .execute()
            )
            next_token = listing.get("nextPageToken")
            seen_threads: set[str] = set()
            threads: list[RawThread] = []
            for item in listing.get("messages", []):
                thread_id = item.get("threadId")
                if not thread_id or thread_id in seen_threads:
                    continue
                seen_threads.add(thread_id)
                thread = (
                    service.users()
                    .threads()
                    .get(userId="me", id=thread_id, format="full")
                    .execute()
                )
                threads.append(self._thread_to_raw_thread(thread, account_email))
        except RefreshError as exc:
            raise ProviderError(_AUTH_ERROR_MESSAGE) from exc
        except HttpError as exc:
            if getattr(exc, "status_code", None) == 401 or "401" in str(exc):
                raise ProviderError(_AUTH_ERROR_MESSAGE) from exc
            raise ProviderError(f"Gmail fetch failed: {exc}") from exc
        return threads, next_token

    def _get_account_email(self, service: Resource) -> str:
        """The connected account's own email (cached) — used to label direction."""
        if self._account_email is None:
            profile = service.users().getProfile(userId="me").execute()
            self._account_email = str(profile.get("emailAddress", "")).lower()
        return self._account_email

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _collect_message_ids(
        cls, service: Resource, *, query: str, limit: int | None
    ) -> list[str]:
        """List message ids newest-first (ADR-014).

        Incremental (``limit is None``): a single page for the ``after:`` window —
        the resume window is small. Backfill (``limit`` set): page through via
        ``nextPageToken`` until ``limit`` ids are collected, so a 1000-message import
        spans Gmail's 500-per-page cap.
        """
        messages = service.users().messages()
        if limit is None:
            listing = messages.list(userId="me", q=query).execute()
            return [item["id"] for item in listing.get("messages", [])]

        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < limit:
            page_size = min(_MAX_PAGE_SIZE, limit - len(ids))
            listing = messages.list(
                userId="me", q=query, maxResults=page_size, pageToken=page_token
            ).execute()
            ids.extend(item["id"] for item in listing.get("messages", []))
            page_token = listing.get("nextPageToken")
            if not page_token:
                break
        return ids[:limit]

    def _build_service(self) -> Resource:
        """Load the saved token and build the Gmail client (read-only).

        A missing/unparseable token surfaces as :class:`ProviderError` (re-auth
        needed) rather than an opaque error.
        """
        import json

        try:
            info = json.loads(self._token_json)
            credentials = Credentials.from_authorized_user_info(info, _SCOPES)
        except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
            raise ProviderError(_AUTH_ERROR_MESSAGE) from exc

        if credentials is None or not credentials.valid:
            # Try a non-interactive refresh; if it cannot, surface re-auth.
            from google.auth.transport.requests import Request

            if (
                credentials is not None
                and credentials.expired
                and credentials.refresh_token
            ):
                try:
                    credentials.refresh(Request())
                except RefreshError as exc:
                    raise ProviderError(_AUTH_ERROR_MESSAGE) from exc
            else:
                raise ProviderError(_AUTH_ERROR_MESSAGE)

        # ``cache_discovery=False`` avoids a noisy file-cache warning under uvicorn.
        return build("gmail", "v1", credentials=credentials, cache_discovery=False)

    @staticmethod
    def _cursor_to_ms(cursor: str | None) -> int:
        """Parse the stored cursor (epoch seconds) to epoch milliseconds.

        A malformed/absent cursor is treated as "from the beginning" (0) for the
        purpose of computing the running max — the query window is handled
        separately by :meth:`_build_query`.
        """
        if not cursor:
            return 0
        try:
            return int(cursor) * 1000
        except ValueError:
            return 0

    @staticmethod
    def _build_query(cursor: str | None, limit: int | None = None) -> str:
        """Build the Gmail search query (ADR-014).

        Backfill (``limit`` set): an **empty** query — the most-recent ``limit``
        messages are taken newest-first, with no time bound, so older history is
        reachable. Incremental (``limit is None``): an ``after:`` query using the
        stored cursor (epoch seconds), or a recent window so a first poll does not
        pull the entire mailbox.
        """
        if limit is not None:
            return ""
        if cursor:
            try:
                after_epoch = int(cursor)
            except ValueError:
                after_epoch = 0
        else:
            after_epoch = int((datetime.now(UTC) - _INITIAL_WINDOW).timestamp())
        return f"after:{after_epoch}"

    @classmethod
    def _to_raw_mail(cls, message: dict) -> RawMail:
        """Map a single Gmail ``messages.get`` payload to a :class:`RawMail`.

        Used by the incremental poll (one message at a time). The body is decoded to
        readable text (HTML converted, not stored verbatim) and capped.
        """
        payload = message.get("payload", {})
        headers = cls._headers(payload)
        internal_ms = int(message.get("internalDate", 0))
        received_at = datetime.fromtimestamp(internal_ms / 1000, tz=UTC)
        return RawMail(
            external_id=message["id"],
            from_address=headers.get("from", ""),
            subject=headers.get("subject") or None,
            body=cls._cap(cls._extract_text_body(payload)),
            received_at=received_at,
        )

    @classmethod
    def _thread_to_raw_thread(cls, thread: dict, account_email: str) -> RawThread:
        """Decompose a Gmail thread into a :class:`RawThread` of directioned messages.

        Each message keeps its own readable (HTML-converted) body and a **direction** —
        ``outbound`` when its sender matches the connected account, else ``inbound`` —
        so the conversation renders as a chat. ``thread_id`` is the dedupe key (one row
        per conversation); ``from_address`` is the **counterparty** (first inbound
        sender, or the recipient of an all-outbound thread); ``received_at`` is the
        newest message's time; ``preview`` is a tight flattened text for cheap triage.
        """
        messages = thread.get("messages", [])
        raw_messages: list[RawThreadMessage] = []
        counterparty = ""
        subject: str | None = None
        newest_ms = 0
        for index, message in enumerate(messages):
            payload = message.get("payload", {})
            headers = cls._headers(payload)
            from_value = headers.get("from", "")
            from_email = cls._email_of(from_value)
            direction = (
                "outbound" if from_email and from_email == account_email else "inbound"
            )
            internal_ms = int(message.get("internalDate", 0))
            newest_ms = max(newest_ms, internal_ms)
            sent_at = (
                datetime.fromtimestamp(internal_ms / 1000, tz=UTC)
                if internal_ms
                else datetime.now(UTC)
            )
            if index == 0:
                subject = headers.get("subject") or None
            if not counterparty and direction == "inbound" and from_email:
                counterparty = from_email
            raw_messages.append(
                RawThreadMessage(
                    external_id=str(message.get("id", "")),
                    direction=direction,
                    from_address=from_value,
                    body=cls._cap(cls._extract_text_body(payload)),
                    sent_at=sent_at,
                )
            )
        # All-outbound thread (I reached out, no reply): the counterparty is the
        # recipient of the first message.
        if not counterparty and messages:
            to_value = cls._headers(messages[0].get("payload", {})).get("to", "")
            counterparty = cls._email_of(to_value)
        received_at = (
            datetime.fromtimestamp(newest_ms / 1000, tz=UTC)
            if newest_ms
            else datetime.now(UTC)
        )
        preview = cls._cap(
            _THREAD_SEPARATOR.join(
                f"{'Me' if m.direction == 'outbound' else m.from_address}: {m.body}"
                for m in raw_messages
            ),
            _PREVIEW_MAX_CHARS,
        )
        return RawThread(
            thread_id=str(thread.get("id", "")),
            subject=subject,
            from_address=counterparty,
            received_at=received_at,
            preview=preview,
            messages=raw_messages,
        )

    @staticmethod
    def _headers(payload: dict) -> dict[str, str]:
        return {
            header.get("name", "").lower(): header.get("value", "")
            for header in payload.get("headers", [])
        }

    @staticmethod
    def _email_of(header_value: str) -> str:
        """Extract the lowercased email address from a ``Name <email>`` header."""
        return parseaddr(header_value)[1].lower()

    @classmethod
    def _extract_text_body(cls, payload: dict) -> str:
        """Decode a message payload to **readable plain text** (FR-02 data quality).

        Prefers a ``text/plain`` part. When the message is HTML-only (common for
        recruiter / marketing mail), the ``text/html`` part is **converted to readable
        text** — tags stripped, entities decoded — rather than stored as raw markup,
        which previously made the classifier and the conversation view unusable. The
        result is whitespace-normalized. A body is never fabricated: empty when Gmail
        returned no decodable content.
        """
        # Gather readable text from each source in preference order. Some emails carry
        # an EMPTY ``text/plain`` part with the real content only in ``text/html``, so
        # we fall through to the first source that actually has text (then trim).
        candidates: list[str] = []
        plain = cls._find_part_data(payload, "text/plain")
        if plain is not None:
            candidates.append(cls._normalize(cls._decode(plain)))
        html = cls._find_part_data(payload, "text/html")
        if html is not None:
            candidates.append(cls._normalize(cls._html_to_text(cls._decode(html))))
        data = payload.get("body", {}).get("data")
        if data:
            decoded = cls._decode(data)
            if "html" in payload.get("mimeType", ""):
                decoded = cls._html_to_text(decoded)
            candidates.append(cls._normalize(decoded))

        for raw in candidates:
            if raw.strip():
                return cls._trim_reply(raw)
        return ""

    @staticmethod
    def _trim_reply(text: str) -> str:
        """Keep only a message's **own** new content, cutting the quoted reply history.

        Email replies re-quote the whole prior thread; since the thread is already
        decomposed into separate messages, that quote is pure duplication (and bloats
        the extraction prompt). Cut the body at the **earliest** quoted-reply marker.

        Matching runs against the whole body (not line-by-line) so an attribution that
        soft-wraps across lines — e.g. ``On <date> <name> <email>\\nwrote:`` — is still
        recognised as one marker and cut.
        """
        cut: int | None = None
        for marker in _REPLY_MARKERS:
            found = marker.search(text)
            if found is not None and (cut is None or found.start() < cut):
                cut = found.start()
        if cut is None:
            return text.strip()
        return text[:cut].strip()

    @classmethod
    def _find_part_data(cls, payload: dict, mime_type: str) -> str | None:
        """Depth-first search for the first part of ``mime_type``; return its data."""
        if payload.get("mimeType", "") == mime_type:
            data = payload.get("body", {}).get("data")
            if data:
                return data
        for part in payload.get("parts", []):
            found = cls._find_part_data(part, mime_type)
            if found is not None:
                return found
        return None

    @staticmethod
    def _html_to_text(html: str) -> str:
        """Convert an HTML email body to readable text (tags out, entities decoded)."""
        parser = _HtmlToTextParser()
        try:
            parser.feed(html)
            parser.close()
        except (ValueError, AssertionError):  # malformed markup — keep what parsed
            pass
        return unescape(parser.get_text())

    @staticmethod
    def _normalize(text: str) -> str:
        """Trim each line and collapse runs of blank lines / inline whitespace."""
        text = re.sub(r"[ \t ]+", " ", text)
        text = "\n".join(line.strip() for line in text.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _cap(text: str, max_chars: int = _MAX_BODY_CHARS) -> str:
        """Cap a stored body so huge newsletters don't bloat the DB / classifier."""
        if len(text) <= max_chars:
            return text
        return text[:max_chars].rstrip() + "\n\n[… truncated]"

    @staticmethod
    def _decode(data: str) -> str:
        """Base64url-decode a Gmail body segment to UTF-8 text (lenient)."""
        return base64.urlsafe_b64decode(data.encode("ascii")).decode(
            "utf-8", errors="replace"
        )
