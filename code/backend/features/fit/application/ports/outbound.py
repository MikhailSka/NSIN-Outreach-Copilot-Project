"""Outbound port for the fit feature (hexagonal boundary, ADR-003).

This ``typing.Protocol`` is the contract the application layer depends on; the
Postgres adapter in ``adapters/outbound/postgres`` implements it, and the
in-memory fake in ``tests/fakes`` implements it for unit tests. Every signature
speaks **only** the domain :class:`Flag`, scalars and UUIDs — never an ORM model
or ``AsyncSession``.

Flags are 1:N per conversation and are **recomputed wholesale** each pipeline
run, so the central operation is ``replace_all``: delete the conversation's
existing flags, then insert the freshly computed batch (no accumulation across
runs). ``@runtime_checkable`` mirrors the other feature ports so adapters can be
asserted against the Protocol in tests.
"""

from typing import Protocol, runtime_checkable
from uuid import UUID

from features.fit.domain.models import Flag


@runtime_checkable
class FlagRepository(Protocol):
    """Persistence for a conversation's advisory flags (FR-08)."""

    async def list_by_conversation(self, conversation_id: UUID) -> list[Flag]:
        """Return every flag for the conversation (empty list when none)."""
        ...

    async def replace_all(
        self, conversation_id: UUID, flags: list[Flag]
    ) -> list[Flag]:
        """Delete the conversation's existing flags, insert ``flags``, return them.

        An empty ``flags`` list therefore clears all flags for the conversation.
        """
        ...

    async def add(self, flag: Flag) -> Flag:
        """Insert a SINGLE flag without touching the conversation's other flags.

        Distinct from ``replace_all`` (the wholesale pipeline recompute): used by the
        FR-11 duplicate suggester to add one advisory ``ambiguous`` flag alongside
        whatever the fit pipeline already produced.
        """
        ...

    async def get(self, flag_id: UUID) -> Flag | None:
        """Return the flag by id, or ``None`` when it does not exist."""
        ...

    async def update(self, flag: Flag) -> Flag:
        """Persist changes to an existing flag and return the stored value."""
        ...
