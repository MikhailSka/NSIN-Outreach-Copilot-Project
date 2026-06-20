"""Outbound ports for the drafting feature (hexagonal boundary, ADR-003).

This ``typing.Protocol`` is the contract the application layer depends on. The
Postgres repository in ``adapters/outbound`` implements it, and the in-memory fake
in ``tests/fakes`` implements it for unit tests. Every signature speaks **only**
the domain ``Draft``, scalars and UUIDs — never an ORM model or an
``AsyncSession``.

The 1:N draft model means a conversation can have many drafts but only one
``is_current=True`` at a time. The canonical regeneration lifecycle is
``demote_current`` (flip the live one to ``False``) followed by ``add`` (insert
the new live one), so ``get_current`` always returns at most one row.

``@runtime_checkable`` mirrors ``shared/llm/port.py`` and the other feature ports
so adapters can be asserted against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.drafting.domain.models import Draft


@runtime_checkable
class DraftRepository(Protocol):
    """Persistence for a conversation's reply drafts (FR-07, 1:N)."""

    async def get_current(self, conversation_id: UUID) -> Draft | None:
        """Return the ``is_current=True`` draft for this conversation, or None."""
        ...

    async def add(self, draft: Draft) -> Draft:
        """Persist a new draft, returning it with ``id`` / ``generated_at`` set."""
        ...

    async def update(self, draft: Draft) -> Draft:
        """Persist an in-place change to an existing draft (matched by ``id``).

        Used by the FR-15 edit flow to store the user's inline revision
        (``edited_body`` / ``edited_by_user``) without creating a new draft row —
        unlike ``add``, which always inserts. The draft's ``id`` must be set.
        """
        ...

    async def demote_current(self, conversation_id: UUID) -> None:
        """Flip any existing current draft for this conversation to ``is_current=False``."""
        ...
