"""UpdateFlag use case (FR-08).

Applies a user's response to an advisory flag: dismiss it and/or attach a note.
Only the fields the caller actually supplies are changed; every other field is
preserved — a true partial update via :func:`dataclasses.replace` on the frozen
domain object. ``user_note=None`` is a *meaningful* value (clear the note), so it
must be distinguishable from "not supplied"; a private ``_UNSET`` sentinel draws
that line (the HTTP layer passes only the keys the client sent).

Raises :class:`NotFoundError` when no flag has the given id (the HTTP layer maps
that to 404). Depends only on the ``FlagRepository`` port, so it is unit tested
against the in-memory fake.
"""

from dataclasses import replace
from enum import Enum
from uuid import UUID

from features.fit.application.ports.outbound import FlagRepository
from features.fit.domain.models import Flag
from shared.errors import NotFoundError


class _Unset(Enum):
    """Single-member sentinel enum (mypy narrows it cleanly) for 'arg not supplied'."""

    token = 0


_UNSET = _Unset.token


class UpdateFlag:
    """Persist a user's partial update (dismiss / note) to a flag (FR-08)."""

    def __init__(self, flags: FlagRepository) -> None:
        self._flags = flags

    async def execute(
        self,
        *,
        flag_id: UUID,
        dismissed: bool | _Unset = _UNSET,
        user_note: str | None | _Unset = _UNSET,
    ) -> Flag:
        existing = await self._flags.get(flag_id)
        if existing is None:
            raise NotFoundError(f"No flag exists with id {flag_id}")

        if dismissed is _UNSET and user_note is _UNSET:
            return existing

        updated = replace(
            existing,
            dismissed=existing.dismissed if dismissed is _UNSET else dismissed,
            user_note=existing.user_note if user_note is _UNSET else user_note,
        )
        return await self._flags.update(updated)
