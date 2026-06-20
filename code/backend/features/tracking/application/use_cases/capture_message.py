"""CaptureMessage use case (FR-11 — duplicate / already-contacted detection).

The attach-vs-new decision that sits in front of the tracker. For each new inbound
message it decides whether to **attach** to an existing thread or **open** a new one:

1. **Strong key (email).** If the message carries an email and that (normalized)
   address already belongs to a contact WITH an open conversation, the message is
   appended to that conversation verbatim and the EXISTING conversation id is
   returned — no new conversation, no duplicated contact. This keeps one coherent
   history per recruiter relationship (FR-11 / FR-09).

2. **Otherwise, open a new conversation** via :class:`CreateConversation` (which
   still reuses the contact when the email matches but had no *open* conversation,
   so re-engaging a closed thread starts a fresh one).

3. **Weak signal (fuzzy name).** When a new conversation was opened and a
   :class:`DuplicateSuggestionPort` is wired, scan the other contacts for a
   near-identical name (``name_similarity >= _NAME_MATCH_THRESHOLD``) that also has
   an open conversation. The best such candidate is surfaced as an advisory
   "possible duplicate" suggestion — it is **never** auto-merged (FR-11 business
   rule: name+company fuzzy requires user confirmation).

Depends only on the outbound ports + the two existing tracking use-cases, so it is
unit-tested against the in-memory fakes. The return type is always a ``UUID`` (the
existing id on attach, the new id otherwise) so the intake ``ConversationCreator``
bridge keeps its contract.
"""

from datetime import datetime
from uuid import UUID

from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
    DuplicateSuggestionPort,
)
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact, Conversation
from features.tracking.domain.rules import name_similarity, normalize_email
from shared.db.enums import Channel, Direction, MessageSource

# A new message whose recruiter name is at least this similar to an existing
# recruiter's (0..1) is surfaced as a *possible* duplicate for the user to confirm.
_NAME_MATCH_THRESHOLD = 0.8


class CaptureMessage:
    """Route a new message: attach to an open thread on an email match, else open
    a new conversation and (optionally) suggest a fuzzy-name duplicate (FR-11)."""

    def __init__(
        self,
        contacts: ContactRepository,
        conversations: ConversationRepository,
        append_message: AppendMessage,
        create_conversation: CreateConversation,
        suggester: DuplicateSuggestionPort | None = None,
    ) -> None:
        self._contacts = contacts
        self._conversations = conversations
        self._append_message = append_message
        self._create_conversation = create_conversation
        self._suggester = suggester

    async def execute(
        self,
        *,
        contact: Contact,
        channel: Channel,
        body: str,
        sent_at: datetime,
        source: MessageSource,
        direction: Direction = Direction.inbound,
        external_id: str | None = None,
    ) -> UUID:
        # 1. Strong key — attach to an existing OPEN conversation for this email.
        attached = await self._try_attach(
            contact=contact,
            channel=channel,
            body=body,
            sent_at=sent_at,
            source=source,
            direction=direction,
            external_id=external_id,
        )
        if attached is not None:
            return attached

        # 2. Otherwise open a new conversation (CreateConversation still reuses the
        #    contact when the email matches but had no open conversation).
        conversation = await self._create_conversation.execute(
            contact=contact,
            channel=channel,
            body=body,
            sent_at=sent_at,
            source=source,
            direction=direction,
            external_id=external_id,
        )
        assert conversation.id is not None  # set by the repository on persist

        # 3. Weak signal — surface (never auto-merge) a fuzzy-name duplicate.
        await self._maybe_suggest_duplicate(contact, conversation)
        return conversation.id

    async def _try_attach(
        self,
        *,
        contact: Contact,
        channel: Channel,
        body: str,
        sent_at: datetime,
        source: MessageSource,
        direction: Direction,
        external_id: str | None,
    ) -> UUID | None:
        """Append to the existing open conversation when the email matches; else
        return ``None`` so the caller opens a new conversation."""
        if not contact.email:
            return None
        existing = await self._contacts.get_by_email(normalize_email(contact.email))
        if existing is None or existing.id is None:
            return None
        open_conv = await self._conversations.find_open_by_contact(existing.id)
        if open_conv is None or open_conv.id is None:
            return None

        await self._append_message.execute(
            conversation_id=open_conv.id,
            body=body,
            direction=direction,
            channel=channel,
            source=source,
            sent_at=sent_at,
            external_id=external_id,
        )
        return open_conv.id

    async def _maybe_suggest_duplicate(
        self, contact: Contact, conversation: Conversation
    ) -> None:
        """Emit an advisory suggestion for the best fuzzy-name candidate (FR-11).

        A candidate qualifies when it is a *different* contact, its name is at least
        ``_NAME_MATCH_THRESHOLD`` similar to the new message's sender, and it has an
        open conversation. The single best (highest-scoring) candidate is surfaced;
        nothing is merged.
        """
        if self._suggester is None or not contact.name:
            return

        best_conv: Conversation | None = None
        best_label = ""
        best_score = _NAME_MATCH_THRESHOLD
        for other in await self._contacts.list_all():
            if other.id is None or other.id == conversation.contact_id:
                continue  # skip the contact this conversation was just created for
            score = name_similarity(contact.name, other.name)
            if score < best_score:
                continue
            candidate_conv = await self._conversations.find_open_by_contact(other.id)
            if candidate_conv is None or candidate_conv.id is None:
                continue
            best_score = score
            best_conv = candidate_conv
            best_label = other.name or "(same recruiter)"

        if best_conv is not None and best_conv.id is not None:
            await self._suggester.suggest(
                conversation_id=conversation.id,  # type: ignore[arg-type]
                matched_conversation_id=best_conv.id,
                matched_label=best_label,
            )
