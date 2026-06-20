"""Outbound ports for the intake feature (hexagonal boundary, ADR-003).

This ``typing.Protocol`` is the contract the intake application layer depends on to
turn a pasted message into a tracked conversation. Its signature speaks **only**
scalars, the shared enums, datetimes, and a UUID — never an ORM model, an
``AsyncSession``, or another feature's domain type. That is what keeps ``IngestPaste``
unit-testable against an in-memory fake and what lets the composition root bridge it
to the tracking feature without ``intake`` ever importing ``features.tracking``
(features must not import one another).

``@runtime_checkable`` mirrors the tracking/profile ports so adapters (and the
composition-root bridge) can be asserted against the Protocol in tests.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from shared.db.enums import Channel, MessageSource
from shared.mail.port import RawThread


@runtime_checkable
class ConversationCreator(Protocol):
    """Creates a tracked conversation from a single intake message (FR-03).

    The composition root implements this by delegating to the tracking feature's
    ``CreateConversation`` use-case; tests implement it with an in-memory fake.
    Returns the id of the conversation that was opened.
    """

    async def create_from_intake(
        self,
        *,
        body: str,
        channel: Channel,
        source: MessageSource,
        sender_name: str | None,
        sender_email: str | None,
        sent_at: datetime,
    ) -> UUID: ...


@runtime_checkable
class MailCursorStore(Protocol):
    """Persists the Gmail incremental-sync cursor (FR-02 / ADR-014).

    The cursor is the resume point for ``SyncMailbox``: ``get`` reads it before a
    poll, ``set`` writes the new one after. The composition root implements this
    over the settings row (where the connected token also lives); tests use an
    in-memory fake. It speaks only an opaque ``str`` cursor — intake never imports
    the settings feature.
    """

    async def get(self) -> str | None: ...

    async def set(self, cursor: str | None) -> None: ...


@dataclass(frozen=True, slots=True)
class ImportedMessage:
    """One decomposed, directioned message of a staged thread (FR-09 chat shape).

    ``direction`` is ``"inbound"`` (from the counterparty) or ``"outbound"`` (from
    "me"); ``external_id`` is the per-message dedupe key. Stage 3 turns these into
    real ``message`` rows.
    """

    external_id: str
    direction: str
    from_address: str
    body: str
    sent_at: datetime


@dataclass(frozen=True, slots=True)
class ImportedEmail:
    """One staged Gmail **thread** (FR-02 / ADR-014) — the application view.

    Mirrors the ``imported_email`` row the staged import moves through its stages.
    ``status`` is the stage string (``pending`` / ``relevant`` / ``not_relevant`` /
    ``analyzed``); ``body`` is the short triage preview; ``messages`` are the
    decomposed, directioned messages Stage 3 consolidates into a conversation.
    """

    id: UUID
    external_id: str
    from_address: str
    subject: str | None
    body: str
    received_at: datetime
    status: str
    messages: tuple[ImportedMessage, ...] = ()


@dataclass(frozen=True, slots=True)
class ImportCounts:
    """Per-stage row counts for the import progress bar (FR-02 / ADR-014).

    ``total`` is every loaded row; the rest break it down by ``status``. ``done`` is
    True when nothing remains to triage or analyze (``pending == 0 and relevant == 0``)
    and at least one row was loaded — the signal to finalize (set the cursor).
    """

    total: int
    pending: int
    relevant: int
    not_relevant: int
    analyzed: int

    @property
    def done(self) -> bool:
        return self.total > 0 and self.pending == 0 and self.relevant == 0


@runtime_checkable
class ImportedEmailStore(Protocol):
    """Staging store for the Gmail history import (FR-02 / ADR-014).

    The raw landing zone the three stages move rows through. ``store_pending`` is
    Stage 1 (idempotent insert, skipping ``external_id``s already staged);
    ``next_pending`` / ``next_relevant`` feed Stages 2 / 3 their next batch; ``mark``
    advances a row's status; ``counts`` drives the progress bar; ``newest_cursor``
    yields the resume cursor (epoch seconds of the newest loaded message). The
    composition root implements this with Postgres; tests use an in-memory fake.
    """

    async def store_pending(self, threads: list[RawThread]) -> int: ...

    async def next_pending(self, limit: int) -> list[ImportedEmail]: ...

    async def next_relevant(self, limit: int) -> list[ImportedEmail]: ...

    async def mark(
        self, email_id: UUID, status: str, conversation_id: UUID | None = None
    ) -> None: ...

    async def counts(self) -> ImportCounts: ...

    async def newest_cursor(self) -> str | None: ...

    async def delete_all(self) -> int:
        """Delete **every** staged import row (FR-18 reset-history). Returns the count
        removed (idempotent: 0 when the staging table was already empty)."""
        ...
