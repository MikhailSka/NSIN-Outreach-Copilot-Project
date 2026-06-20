"""In-memory fakes for the drafting feature's outbound ports (FR-07).

Used by unit tests. Implements:
- ``InMemoryDraftRepository`` — implements ``DraftRepository`` Protocol
  without any I/O.

The 1:N draft model means a conversation can have many drafts but only one
``is_current=True`` at a time.  ``demote_current`` flips the existing current
draft to ``is_current=False`` before a new one is added; ``get_current`` returns
the one with ``is_current=True``.

IDs and timestamps are assigned with ``uuid4()`` / ``datetime.now(UTC)`` to
mirror what the real Postgres adapter does.

All fakes mirror the conventions established in ``extraction_fakes.py`` and
``research_fakes.py``.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

# These modules are the target of the RED phase — they do not exist yet.
# The tests that import this fake will fail with ImportError (RED) until the
# implementer creates the production files.
from features.drafting.domain.models import Draft
from features.drafting.application.ports.outbound import DraftRepository  # noqa: F401


class InMemoryDraftRepository:
    """Implements ``DraftRepository`` Protocol (async).

    Stores all drafts in a list keyed by record position (append-only).
    ``get_current`` scans for ``is_current=True``; there should be at most one.
    ``demote_current`` flips the existing current draft to ``is_current=False``.
    ``add`` assigns ``id`` / ``generated_at`` and appends.
    """

    def __init__(self) -> None:
        self._drafts: list[Draft] = []

    async def get_current(self, conversation_id: UUID) -> Draft | None:
        """Return the draft with ``is_current=True`` for this conversation, or None."""
        for draft in reversed(self._drafts):
            if draft.conversation_id == conversation_id and draft.is_current:
                return draft
        return None

    async def demote_current(self, conversation_id: UUID) -> None:
        """Set ``is_current=False`` on all existing current drafts for this conversation."""
        self._drafts = [
            replace(d, is_current=False)
            if d.conversation_id == conversation_id and d.is_current
            else d
            for d in self._drafts
        ]

    async def add(self, draft: Draft) -> Draft:
        """Persist a new draft, assigning ``id`` and ``generated_at``."""
        now = datetime.now(UTC)
        persisted = replace(
            draft,
            id=uuid4(),
            generated_at=now,
        )
        self._drafts.append(persisted)
        return persisted

    async def update(self, draft: Draft) -> Draft:
        """Persist changes to an existing draft (matched by ``id``).

        Mirrors the Postgres adapter: the draft must already have been added
        (its ``id`` is set). The stored record is replaced in place and the
        updated domain object is returned.
        """
        if draft.id is None:
            raise ValueError("Cannot update a draft without an id.")
        for index, existing in enumerate(self._drafts):
            if existing.id == draft.id:
                self._drafts[index] = draft
                return draft
        raise ValueError(f"Draft {draft.id} not found.")

    # ------------------------------------------------------------------
    # Convenience helpers for assertions.
    # ------------------------------------------------------------------

    def all_drafts(self) -> list[Draft]:
        return list(self._drafts)

    def all_for_conversation(self, conversation_id: UUID) -> list[Draft]:
        return [d for d in self._drafts if d.conversation_id == conversation_id]

    def count(self) -> int:
        return len(self._drafts)

    def count_current(self, conversation_id: UUID) -> int:
        return sum(
            1
            for d in self._drafts
            if d.conversation_id == conversation_id and d.is_current
        )
