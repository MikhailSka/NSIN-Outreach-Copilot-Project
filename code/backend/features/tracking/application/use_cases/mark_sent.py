"""MarkSent use case (FR-15).

Records that the user sent their approved (possibly edited) reply on their own
mail/LinkedIn — the app never transmits anything itself (FR-15: no auto-send in
v1). The use-case:

- appends an OUTBOUND :class:`Message` with the verbatim ``final_body`` (FR-09),
  on the conversation's own channel, ``source=MessageSource.manual``;
- recomputes ``needs_response`` from the full thread (it clears, since the latest
  message is now outbound) and persists it on the conversation;
- advances the stage from ``new``/``researching`` → ``replied`` (FR-10), writing
  an append-only ``stage_event`` — but only as an *advance*: a conversation already
  past ``replied`` (e.g. ``interview``) keeps its stage.

Idempotency (FR-15 error scenario "mark-sent on an already-sent draft → no
duplicate outbound message"): when the latest message is already an outbound with
the same ``final_body``, the use-case is a no-op and returns the conversation
unchanged — no second outbound, no extra stage_event.

Raises :class:`NotFoundError` for an unknown conversation. Depends only on the
outbound ports (no SQLAlchemy, no FastAPI), so it is unit-tested against the
in-memory fakes.
"""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID

from features.tracking.application.ports.outbound import (
    ConversationRepository,
    MessageRepository,
    StageEventRepository,
)
from features.tracking.domain.models import Conversation, Message, StageEvent
from features.tracking.domain.rules import compute_needs_response
from shared.db.enums import ConversationStage, Direction, MessageSource
from shared.errors import NotFoundError

# Stages from which sending advances the pipeline to ``replied`` (FR-10). A
# conversation already past these keeps its stage — mark-sent only advances.
_ADVANCE_FROM: frozenset[ConversationStage] = frozenset(
    {ConversationStage.new, ConversationStage.researching}
)


class MarkSent:
    """Append the user's sent reply, clear ``needs_response``, advance stage (FR-15)."""

    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
        stage_events: StageEventRepository,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._stage_events = stage_events

    async def execute(
        self, *, conversation_id: UUID, final_body: str
    ) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        # Idempotency: if the most recent message is already this outbound reply,
        # do nothing more and return the conversation untouched (FR-15).
        latest = await self._messages.latest_for_conversation(conversation_id)
        if (
            latest is not None
            and latest.direction is Direction.outbound
            and latest.body == final_body
        ):
            return conversation

        await self._messages.add(
            Message(
                conversation_id=conversation_id,
                direction=Direction.outbound,
                channel=conversation.channel,
                source=MessageSource.manual,
                body=final_body,
                sent_at=datetime.now(UTC),
            )
        )

        # Recompute from the full thread: the latest message is now outbound, so
        # the conversation no longer awaits the owner's reply (FR-09).
        thread = await self._messages.list_by_conversation(conversation_id)
        needs_response = compute_needs_response(thread)

        # Advance the stage only from new/researching → replied (FR-10); never
        # downgrade a conversation that is already further along.
        if conversation.stage in _ADVANCE_FROM:
            await self._stage_events.add(
                StageEvent(
                    conversation_id=conversation_id,
                    from_stage=conversation.stage,
                    to_stage=ConversationStage.replied,
                )
            )
            updated = replace(
                conversation,
                needs_response=needs_response,
                stage=ConversationStage.replied,
            )
        else:
            updated = replace(conversation, needs_response=needs_response)

        return await self._conversations.update(updated)
