"""IngestPaste use case (FR-03 — manual paste intake).

Turns a recruiter message the user pasted into a tracked conversation. It applies the
domain rules (the body must be non-empty after trimming; the optional message date may
not be absurdly far in the future) and then hands the verbatim, stripped body to the
:class:`ConversationCreator` port, stamping the message's **real source date** as its
``sent_at`` (FR-03 / FR-09).

``message_date`` is the optional date picker that **defaults to today** and is
user-overridable: when supplied it becomes the captured ``message.sent_at`` (so a
back-dated paste orders into its true place in the thread + list and buckets under that
date in analytics); when omitted it defaults to now (UTC). A naive datetime is assumed
to be UTC. The insert/capture time stays audit-only on the row and is never used for
ordering.

Depends only on the outbound port (no SQLAlchemy, no FastAPI, no other feature), so
it is unit-tested against the in-memory fake. ``job_url`` is accepted now so the HTTP
contract is stable, but it is **not** persisted this increment — the research pipeline
(FR-06) consumes it later, so it is deliberately not forwarded to the creator.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from features.intake.application.ports.outbound import ConversationCreator
from features.intake.domain.rules import normalize_paste_body
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType, Channel, MessageSource
from shared.errors import ValidationError

# A user-set paste date a little ahead of "now" is fine (clock skew, time zones), but a
# date far in the future is a typo — reject it rather than letting it sort to the top of
# every thread/list forever. One day of slack covers any plausible TZ/skew gap.
_MAX_FUTURE_SKEW = timedelta(days=1)


class IngestPaste:
    """Open a conversation from a manually pasted recruiter message (FR-03)."""

    def __init__(
        self,
        creator: ConversationCreator,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._creator = creator
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        body: str,
        channel: Channel = Channel.linkedin,
        sender_name: str | None = None,
        sender_email: str | None = None,
        job_url: str | None = None,
        message_date: datetime | None = None,
    ) -> UUID:
        body = normalize_paste_body(body)
        sent_at = self._resolve_sent_at(message_date)
        conversation_id = await self._creator.create_from_intake(
            body=body,
            channel=channel,
            source=MessageSource.paste,
            sender_name=sender_name,
            sender_email=sender_email,
            sent_at=sent_at,
        )
        # A manually pasted message is a ``message_added`` value event; bucket it on the
        # message's source date (``sent_at``), not capture time (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.message_added,
            occurred_at=sent_at,
            conversation_id=conversation_id,
        )
        return conversation_id

    @staticmethod
    def _resolve_sent_at(message_date: datetime | None) -> datetime:
        """The message's source date: the user-set ``message_date`` (normalized to a
        UTC-aware datetime) when given and not absurdly future, else now (UTC)."""
        now = datetime.now(UTC)
        if message_date is None:
            return now
        # Treat a naive datetime as UTC (the API boundary speaks UTC); normalize an
        # aware one to UTC so ordering/bucketing is in a single, consistent zone.
        sent_at = (
            message_date.replace(tzinfo=UTC)
            if message_date.tzinfo is None
            else message_date.astimezone(UTC)
        )
        if sent_at > now + _MAX_FUTURE_SKEW:
            raise ValidationError("message_date cannot be in the future")
        return sent_at
