"""In-memory fakes that implement the outbound ports from
``features.tracking.application.ports.outbound``.

Used by unit tests for FR-09/FR-10 tracking use-cases. They satisfy the
Protocols without any I/O, database, or filesystem access. All state is stored
in plain Python dicts/lists. IDs are assigned with uuid4(); timestamps with
``datetime.now(UTC)``.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from features.tracking.domain.models import (
    Contact,
    Conversation,
    Message,
    Note,
    StageEvent,
)


class InMemoryContactRepository:
    """Implements ContactRepository Protocol (async)."""

    def __init__(self) -> None:
        self._records: dict[UUID, Contact] = {}

    async def add(self, contact: Contact) -> Contact:
        assigned = replace(
            contact,
            id=uuid4(),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._records[assigned.id] = assigned  # type: ignore[index]
        return assigned

    async def get(self, contact_id: UUID) -> Contact | None:
        return self._records.get(contact_id)

    async def get_by_email(self, email: str) -> Contact | None:
        for c in self._records.values():
            if c.email == email:
                return c
        return None

    async def list_all(self) -> list[Contact]:
        return list(self._records.values())

    async def update(self, contact: Contact) -> Contact:
        if contact.id is None or contact.id not in self._records:
            raise ValueError(f"Contact {contact.id} not found.")
        updated = replace(contact, updated_at=datetime.now(UTC))
        self._records[updated.id] = updated  # type: ignore[index]
        return updated

    async def delete_all(self) -> int:
        # FR-18 reset: drop every contact, returning how many were removed.
        removed = len(self._records)
        self._records.clear()
        return removed

    # Convenience helpers for assertions in tests.
    def all_contacts(self) -> list[Contact]:
        return list(self._records.values())

    def count(self) -> int:
        return len(self._records)


class InMemoryConversationRepository:
    """Implements ConversationRepository Protocol (async).

    Conversations that arrive without a ``status``, ``stage``, ``direction``,
    or ``needs_response`` get the same server defaults the real Postgres schema
    applies so use-case assertions work identically against this fake.
    """

    def __init__(self) -> None:
        self._records: dict[UUID, Conversation] = {}

    async def add(self, conversation: Conversation) -> Conversation:
        from shared.db.enums import ConversationStage, ConversationStatus, Direction

        assigned = replace(
            conversation,
            id=uuid4(),
            # Mirror Postgres server defaults.
            direction=conversation.direction if conversation.direction is not None else Direction.inbound,
            status=conversation.status if conversation.status is not None else ConversationStatus.open,
            stage=conversation.stage if conversation.stage is not None else ConversationStage.new,
            needs_response=conversation.needs_response if conversation.needs_response is not None else False,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._records[assigned.id] = assigned  # type: ignore[index]
        return assigned

    async def get(self, conversation_id: UUID) -> Conversation | None:
        return self._records.get(conversation_id)

    async def update(self, conversation: Conversation) -> Conversation:
        if conversation.id is None or conversation.id not in self._records:
            raise ValueError(f"Conversation {conversation.id} not found.")
        updated = replace(conversation, updated_at=datetime.now(UTC))
        self._records[updated.id] = updated  # type: ignore[index]
        return updated

    async def delete(self, conversation_id: UUID) -> bool:
        # Real DB cascades the children; the fake holds only conversations, so it just
        # drops the record. Returns False (no-op) when absent (FR-18 idempotency).
        return self._records.pop(conversation_id, None) is not None

    async def delete_all(self) -> int:
        # FR-18 reset: drop every conversation (the real DB cascades the children).
        removed = len(self._records)
        self._records.clear()
        return removed

    async def list_by_contact(self, contact_id: UUID) -> list[Conversation]:
        return [c for c in self._records.values() if c.contact_id == contact_id]

    async def find_open_by_contact(self, contact_id: UUID) -> Conversation | None:
        from shared.db.enums import ConversationStatus

        candidates = [
            c
            for c in self._records.values()
            if c.contact_id == contact_id and c.status is ConversationStatus.open
        ]
        if not candidates:
            return None
        # Most recently updated wins when several are open (mirrors the SQL adapter
        # ORDER BY updated_at DESC); fall back to created_at for stability.
        return max(
            candidates,
            key=lambda c: (
                c.updated_at or datetime.min.replace(tzinfo=UTC),
                c.created_at or datetime.min.replace(tzinfo=UTC),
            ),
        )

    async def list_open(self) -> list[Conversation]:
        from shared.db.enums import ConversationStatus

        return [
            c for c in self._records.values() if c.status is ConversationStatus.open
        ]

    # Convenience helpers.
    def all_conversations(self) -> list[Conversation]:
        return list(self._records.values())

    def count(self) -> int:
        return len(self._records)


class InMemoryMessageRepository:
    """Implements MessageRepository Protocol (async).

    Messages are stored in insertion order. ``list_by_conversation`` returns
    them sorted by ``sent_at`` to match the Postgres ORDER BY behaviour.
    ``latest_for_conversation`` returns the one with the greatest ``sent_at``.
    """

    def __init__(self) -> None:
        self._records: list[Message] = []

    async def add(self, message: Message) -> Message:
        assigned = replace(
            message,
            id=uuid4(),
            ingested_at=datetime.now(UTC),
        )
        self._records.append(assigned)
        return assigned

    async def get_by_external_id(self, external_id: str) -> Message | None:
        for m in self._records:
            if m.external_id == external_id:
                return m
        return None

    async def list_by_conversation(self, conversation_id: UUID) -> list[Message]:
        matches = [m for m in self._records if m.conversation_id == conversation_id]
        return sorted(matches, key=lambda m: m.sent_at)

    async def latest_for_conversation(self, conversation_id: UUID) -> Message | None:
        matches = [m for m in self._records if m.conversation_id == conversation_id]
        if not matches:
            return None
        return max(matches, key=lambda m: m.sent_at)

    async def reassign_conversation(
        self, from_conversation_id: UUID, to_conversation_id: UUID
    ) -> int:
        moved = 0
        for i, m in enumerate(self._records):
            if m.conversation_id == from_conversation_id:
                self._records[i] = replace(m, conversation_id=to_conversation_id)
                moved += 1
        return moved

    # Convenience helpers.
    def all_messages(self) -> list[Message]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)


class InMemoryStageEventRepository:
    """Implements StageEventRepository Protocol (async).

    ``list_by_conversation`` returns events ordered by ``at`` (or by insertion
    order when ``at`` is None, which mirrors the Postgres BIGINT identity
    ordering used as a proxy for time during tests).
    """

    def __init__(self) -> None:
        self._records: list[StageEvent] = []
        self._next_id: int = 1

    async def add(self, event: StageEvent) -> StageEvent:
        assigned = replace(
            event,
            id=self._next_id,
            at=event.at if event.at is not None else datetime.now(UTC),
        )
        self._next_id += 1
        self._records.append(assigned)
        return assigned

    async def list_by_conversation(self, conversation_id: UUID) -> list[StageEvent]:
        matches = [e for e in self._records if e.conversation_id == conversation_id]
        return sorted(matches, key=lambda e: (e.at or datetime.min.replace(tzinfo=UTC), e.id or 0))

    # Convenience helpers.
    def all_events(self) -> list[StageEvent]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)


class InMemoryNoteRepository:
    """Implements NoteRepository Protocol (async).

    Notes are stored in insertion order; ``list_by_conversation`` returns them NEWEST
    FIRST (greatest ``created_at`` first) to match the Postgres ``ORDER BY created_at
    DESC``. ``add`` assigns ``id`` + ``created_at``; ``delete`` returns whether a row was
    removed (idempotent).
    """

    def __init__(self) -> None:
        self._records: list[Note] = []

    async def add(self, note: Note) -> Note:
        assigned = replace(
            note,
            id=uuid4(),
            created_at=datetime.now(UTC),
        )
        self._records.append(assigned)
        return assigned

    async def list_by_conversation(self, conversation_id: UUID) -> list[Note]:
        matches = [n for n in self._records if n.conversation_id == conversation_id]
        # Newest first; mirrors the SQL ORDER BY created_at DESC.
        return sorted(
            matches,
            key=lambda n: n.created_at or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )

    async def delete(self, note_id: UUID) -> bool:
        for i, n in enumerate(self._records):
            if n.id == note_id:
                del self._records[i]
                return True
        return False

    # Convenience helpers.
    def all_notes(self) -> list[Note]:
        return list(self._records)

    def count(self) -> int:
        return len(self._records)


class InMemoryDuplicateSuggester:
    """Implements the FR-11 ``DuplicateSuggestionPort`` (async).

    Records every ``suggest`` call so unit tests can assert it was invoked once
    with the right conversation pair and label, without any persistence.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    async def suggest(
        self,
        *,
        conversation_id: UUID,
        matched_conversation_id: UUID,
        matched_label: str,
    ) -> None:
        self.calls.append(
            {
                "conversation_id": conversation_id,
                "matched_conversation_id": matched_conversation_id,
                "matched_label": matched_label,
            }
        )
