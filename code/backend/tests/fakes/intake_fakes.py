"""In-memory fakes that implement the outbound ports from
``features.intake.application.ports.outbound``.

Used by unit tests for FR-03 intake use-cases. They satisfy the
Protocols without any I/O, database, or filesystem access. State is stored
in plain Python attributes. The creator always returns a fixed UUID so tests
can assert the id returned by the use-case.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from shared.db.enums import Channel, MessageSource


class FakeConversationCreator:
    """Implements ``features.intake.application.ports.outbound.ConversationCreator``.

    Records the keyword arguments of the last ``create_from_intake`` call in
    ``last_call`` so unit tests can assert what was forwarded. Returns a stable
    ``fixed_id`` so callers can verify the returned UUID is threaded through.
    """

    def __init__(self) -> None:
        self.fixed_id: UUID = uuid4()
        self.call_count: int = 0
        self.last_call: dict | None = None

    async def create_from_intake(
        self,
        *,
        body: str,
        channel: Channel,
        source: MessageSource,
        sender_name: str | None,
        sender_email: str | None,
        sent_at: datetime,
    ) -> UUID:
        self.call_count += 1
        self.last_call = {
            "body": body,
            "channel": channel,
            "source": source,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "sent_at": sent_at,
        }
        return self.fixed_id
