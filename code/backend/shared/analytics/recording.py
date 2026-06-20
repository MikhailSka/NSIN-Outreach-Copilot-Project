"""Best-effort helper for emitting an action-event row (FR-13 / ADR-016).

Every value-bearing action records one ``action_event`` row through the
:class:`~shared.analytics.recorder.ActionEventRecorder` port, in the same use-case that
performs the action. Recording must be **non-fatal**: a recorder failure (or no recorder
wired at all) must never break the user action it is measuring (ADR-016 negative
consequence). This one helper centralises that guarantee so every call site is identical:

* ``recorder is None`` → no-op (the use-case was constructed without analytics, e.g. a
  unit test that doesn't care about recording).
* the recorder raises → the exception is swallowed and logged at WARNING, the action
  proceeds. The recorder under-counts by one row rather than failing the action.

``occurred_at`` is the EVENT date (the message's ``sent_at`` / ``received_at`` for
capture-linked actions; the action moment for AI work that has no source date), passed by
the caller — never defaulted to now() here, so the date-provenance fix stays explicit at
each site.
"""

from __future__ import annotations

import logging
from datetime import datetime
from uuid import UUID

from shared.analytics.recorder import ActionEventRecorder
from shared.db.enums import ActionEventType

logger = logging.getLogger(__name__)


async def record_action_safely(
    recorder: ActionEventRecorder | None,
    action_type: ActionEventType,
    *,
    occurred_at: datetime,
    conversation_id: UUID | None = None,
) -> None:
    """Append one ``action_event`` row, swallowing any error (best-effort, ADR-016).

    A no-op when ``recorder`` is ``None``. Any exception from ``recorder.record`` is
    caught and logged — instrumentation never breaks the action being measured.
    """
    if recorder is None:
        return
    try:
        await recorder.record(
            action_type, occurred_at, conversation_id=conversation_id
        )
    except Exception:  # noqa: BLE001 — recording is best-effort; never fail the action
        logger.warning(
            "action_event recording failed for %s (conversation=%s); action proceeds",
            action_type.value,
            conversation_id,
            exc_info=True,
        )
