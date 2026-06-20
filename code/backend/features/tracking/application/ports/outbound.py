"""Outbound ports for the tracking feature (hexagonal boundary, ADR-003).

These ``typing.Protocol`` classes are the contracts the application layer depends
on; the Postgres adapters in ``adapters/outbound/postgres`` implement them. Every
signature speaks **only** the domain dataclasses, scalars, UUIDs, datetimes, and
enums — never an ORM model or ``AsyncSession``. That is what lets use-cases (later
increments) be unit-tested against in-memory fakes and lets the storage engine be
swapped without touching domain or application code.

``@runtime_checkable`` mirrors ``shared/llm/port.py`` so adapters can be asserted
against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.tracking.domain.models import (
    Contact,
    Conversation,
    ConversationFilters,
    Message,
    Note,
    PagedConversations,
    StageEvent,
)


@runtime_checkable
class ContactRepository(Protocol):
    """Persistence for recruiters/senders. ``email`` is the strong match key."""

    async def add(self, contact: Contact) -> Contact: ...

    async def get(self, contact_id: UUID) -> Contact | None: ...

    async def get_by_email(self, email: str) -> Contact | None: ...

    async def list_all(self) -> list[Contact]:
        """Return every contact — the candidate set for the FR-11 fuzzy name scan."""
        ...

    async def update(self, contact: Contact) -> Contact: ...

    async def delete_all(self) -> int:
        """Delete **every** contact (FR-18 reset-history). Call AFTER conversations
        are gone (``conversations.contact_id`` has no cascade). Returns the count
        removed (idempotent: 0 when there were none)."""
        ...


@runtime_checkable
class ConversationRepository(Protocol):
    """Persistence for pipeline records (FR-09/FR-10)."""

    async def add(self, conversation: Conversation) -> Conversation: ...

    async def get(self, conversation_id: UUID) -> Conversation | None: ...

    async def update(self, conversation: Conversation) -> Conversation: ...

    async def set_analysis_status(
        self, conversation_id: UUID, status: str
    ) -> bool:
        """Set ONLY the ADR-006 async-pipeline status ("ready"/"analyzing"/"failed").

        A focused single-column write the capture/re-analyze endpoints and the
        background task use to flip status without rewriting the aggregate. Returns
        ``True`` when a row was updated, ``False`` when the conversation does not
        exist (idempotent — the background failure path must not raise)."""
        ...

    async def delete(self, conversation_id: UUID) -> bool:
        """Delete a conversation; its children cascade in the DB (FR-18). Returns
        ``True`` when a row was removed, ``False`` when none existed (idempotent)."""
        ...

    async def delete_all(self) -> int:
        """Delete **every** conversation (FR-18 reset-history); children cascade in
        the DB. Returns the number of conversations removed (idempotent: 0 when
        there were none)."""
        ...

    async def list_by_contact(self, contact_id: UUID) -> list[Conversation]: ...

    async def find_open_by_contact(self, contact_id: UUID) -> Conversation | None:
        """Return the contact's ``status=open`` conversation for FR-11 attach.

        When several are open, the most recently updated one wins (so a re-contact
        attaches to the live thread). Returns ``None`` when the contact has no open
        conversation (e.g. all closed) — the caller then opens a new one.
        """
        ...

    async def list_open(self) -> list[Conversation]:
        """Every ``status=open`` conversation — the candidate set for the FR-11
        identity-merge dedupe (order unspecified)."""
        ...


@runtime_checkable
class MessageRepository(Protocol):
    """Persistence for the verbatim message thread (FR-09)."""

    async def add(self, message: Message) -> Message: ...

    async def get_by_external_id(self, external_id: str) -> Message | None: ...

    async def list_by_conversation(self, conversation_id: UUID) -> list[Message]: ...

    async def latest_for_conversation(self, conversation_id: UUID) -> Message | None: ...

    async def reassign_conversation(
        self, from_conversation_id: UUID, to_conversation_id: UUID
    ) -> int:
        """Move every message from one conversation to another (FR-11 dedupe merge);
        returns the count moved. Grafts a duplicate's thread onto the survivor before
        the duplicate is deleted."""
        ...


@runtime_checkable
class StageEventRepository(Protocol):
    """Persistence for the append-only stage history (FR-10)."""

    async def add(self, event: StageEvent) -> StageEvent: ...

    async def list_by_conversation(self, conversation_id: UUID) -> list[StageEvent]: ...


@runtime_checkable
class NoteRepository(Protocol):
    """Persistence for the free-tagged user notes on a conversation (FR-09)."""

    async def add(self, note: Note) -> Note:
        """Persist a note and return it with its server-assigned ``id`` + ``created_at``."""
        ...

    async def list_by_conversation(self, conversation_id: UUID) -> list[Note]:
        """Return the conversation's notes NEWEST FIRST (ORDER BY created_at DESC)."""
        ...

    async def delete(self, note_id: UUID) -> bool:
        """Delete a note by id. Returns ``True`` when a row was removed, ``False`` when
        none existed (idempotent)."""
        ...


@runtime_checkable
class ConversationQuery(Protocol):
    """Read-side query for the FR-12 pipeline list.

    A separate port from :class:`ConversationRepository` (which is the write-side,
    one-aggregate-at-a-time persistence): this serves the denormalized,
    filtered-and-paged dashboard read-model. Keeping it distinct follows CQRS — the
    Postgres adapter answers it with a single join across conversations, extractions
    and the goal_fit flag, which the write-side repository has no business doing.
    """

    async def list_conversations(
        self, filters: ConversationFilters
    ) -> PagedConversations: ...


@runtime_checkable
class DuplicateSuggestionPort(Protocol):
    """Outbound sink for the FR-11 advisory "possible duplicate" suggestion.

    A weak (fuzzy-name) match does NOT auto-merge — it only surfaces a hint for the
    user to confirm. Tracking emits that hint through this port so it stays
    decoupled from the ``fit`` feature: the composition root implements it by writing
    an ``ambiguous`` :class:`~features.fit.domain.models.Flag` on the new
    conversation; unit tests implement it with an in-memory fake. ``matched_label``
    is the human-readable name of the existing recruiter the new message resembles.
    """

    async def suggest(
        self,
        *,
        conversation_id: UUID,
        matched_conversation_id: UUID,
        matched_label: str,
    ) -> None: ...
