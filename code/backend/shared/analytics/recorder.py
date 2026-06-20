"""The action-event recorder port (FR-13 / ADR-016) — the analytics WRITE seam.

Every value-bearing action emits ONE :class:`ActionEvent` row through this Protocol,
in the same use-case that performs the action (ADR-016: a missed emit silently
under-counts, so the write lives beside the work). The recorder speaks only the shared
``ActionEventType`` enum, a UUID, and a datetime — no SQLAlchemy, no FastAPI — so the
use-cases stay unit-testable against an in-memory fake.

``occurred_at`` is the **event date** (the message's ``sent_at`` / ``received_at`` for
capture-linked actions; the action moment for research / draft / ai_edit), NOT the
insert time — so a backdated action buckets in its real period (FR-13 date-provenance).

``@runtime_checkable`` mirrors the other ports so adapters/fakes can be asserted against
the Protocol in tests.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable
from uuid import UUID

from shared.db.enums import ActionEventType


@runtime_checkable
class ActionEventRecorder(Protocol):
    """Append one value-action row to the analytics log (FR-13 / ADR-016)."""

    async def record(
        self,
        action_type: ActionEventType,
        occurred_at: datetime,
        conversation_id: UUID | None = None,
    ) -> None:
        """Log that ``action_type`` happened at the EVENT date ``occurred_at``.

        ``conversation_id`` is the owning thread when one exists (``None`` for an event
        that precedes any conversation, e.g. some imports). Implementations write exactly
        one row and never raise on a normal call — instrumentation must not break the
        action it is measuring.
        """
        ...
