"""The mail port — the single seam every email-capture call goes through (ADR-007).

Email auto-capture (FR-02) reads a mailbox behind this Protocol so the rest of the
system never knows whether the messages came from Gmail, an IMAP box, or a test
fake. Adding a provider = implementing :class:`MailPort`; no other code changes
(mirrors the ``LLMProvider`` seam in ``shared/llm/port.py``).

The contract is deliberately tiny: poll returns the *new* messages since a cursor
plus a *new* cursor to resume from. ``RawMail`` is the provider-agnostic, verbatim
view of one fetched message — exactly the fields FR-02 needs to dedupe
(``external_id``), match a sender (``from_address``), store the thread (``body`` +
``subject``), and order by time (``received_at``). It carries no persistence and no
classification: the relevance gate (FR-04) and the tracker decide what happens to it.

``@runtime_checkable`` mirrors the other ports so adapters can be asserted against
the Protocol in tests.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RawMail:
    """One fetched message, verbatim and provider-agnostic (FR-02 data shape).

    ``external_id`` is the provider's stable message id — the FR-02/FR-11 dedupe
    key. ``body`` is the decoded text/plain content, stored verbatim. ``subject`` is
    optional (some messages have none). ``received_at`` is the message time used for
    ordering and as the basis for the resume cursor.
    """

    external_id: str
    from_address: str
    subject: str | None
    body: str
    received_at: datetime


@dataclass(frozen=True, slots=True)
class RawThreadMessage:
    """One message inside a fetched thread, with its **direction** (FR-09 / ADR-014).

    ``direction`` is ``"inbound"`` (from the counterparty) or ``"outbound"`` (from the
    connected account — "me"), decided by comparing the sender to the account's own
    address. ``external_id`` is the provider message id (the per-message dedupe key);
    ``body`` is the decoded, HTML-converted readable text.
    """

    external_id: str
    direction: str
    from_address: str
    body: str
    sent_at: datetime


@dataclass(frozen=True, slots=True)
class RawThread:
    """A whole fetched conversation thread, decomposed into its messages (ADR-014).

    Each thread maps to one tracked conversation. ``thread_id`` is the dedupe key (one
    row per conversation). ``from_address`` is the **counterparty** (the recruiter) —
    the first inbound sender, or the recipient when the thread is all-outbound — so the
    tracker can attach it to the right contact. ``preview`` is a short flattened text
    used for the cheap triage step; ``messages`` are the decomposed, directioned
    messages used to build the chat once a thread is kept.
    """

    thread_id: str
    subject: str | None
    from_address: str
    received_at: datetime
    preview: str
    messages: list[RawThreadMessage]


@runtime_checkable
class MailPort(Protocol):
    """Read-only mailbox access for auto-capture (FR-02 / ADR-007, read-only scope).

    ``poll`` fetches messages and returns them together with a NEW cursor to persist
    and pass to the next poll. Two modes (ADR-014):

    - **incremental** (``limit is None``): fetch messages received *after* ``cursor``
      (``None`` cursor → a recent window).
    - **backfill** (``limit`` set): fetch the **most-recent ``limit``** messages
      regardless of ``cursor`` — the count-based history import on first sync.

    Implementations NEVER modify the mailbox (no marking read, no deleting). An
    auth/poll failure is surfaced as :class:`~shared.errors.ProviderError`, never
    swallowed.
    """

    async def poll(
        self, cursor: str | None, limit: int | None = None
    ) -> tuple[list[RawMail], str | None]: ...

    async def fetch_page(
        self, page_token: str | None, page_size: int
    ) -> tuple[list[RawThread], str | None]:
        """Fetch one page of the most-recent **threads** for the staged import (ADR-014).

        Returns up to ``page_size`` threads (newest-first, no time window), each
        decomposed into its directioned messages, plus an opaque ``next_page_token``
        to pass back for the following page (``None`` when no more). This is the
        batched, resumable Stage-1 (Load) counterpart to :meth:`poll`; it never
        modifies the mailbox.
        """
        ...
