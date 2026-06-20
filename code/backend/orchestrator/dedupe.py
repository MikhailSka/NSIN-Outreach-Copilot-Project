"""DedupeConversations — unite split conversations by extracted identity (FR-11).

Exact-email capture (``CaptureMessage``) cannot merge the same opportunity when it
arrives as SEPARATE threads from DIFFERENT senders (a recruiter's address plus the ATS
notification, or two messages from one hiring platform). After analysis every
conversation has an extraction, so this pass compares EXTRACTED identities
(:mod:`shared.text.identity`) and merges a confident match: the duplicate's thread is
grafted onto the survivor and the duplicate is deleted.

The matcher is conservative — a company must match AND a corroborating tie must hold,
and two different roles at one company never merge — so this errs toward leaving things
apart. The pass is idempotent: re-running finds no new matches. It lives in the
orchestrator because it coordinates tracking (conversations / messages / contacts) and
extraction; the composition root wires the concrete repositories.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from features.extraction.application.ports.outbound import ExtractionRepository
from features.extraction.domain.models import Extraction
from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
    MessageRepository,
)
from features.tracking.domain.models import Contact, Conversation
from features.tracking.domain.rules import compute_needs_response
from shared.text.identity import (
    OpportunityIdentity,
    build_identity,
    is_same_opportunity,
)

logger = logging.getLogger(__name__)

_EPOCH = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class DedupeResult:
    """How many duplicate conversations were merged away this pass."""

    merged: int


@dataclass(frozen=True, slots=True)
class _Bundle:
    """An open conversation with the inputs its identity is built from."""

    conversation: Conversation
    contact: Contact | None
    extraction: Extraction | None
    identity: OpportunityIdentity


class DedupeConversations:
    """Merge open conversations that name the same opportunity (FR-11)."""

    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
        contacts: ContactRepository,
        extractions: ExtractionRepository,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._contacts = contacts
        self._extractions = extractions

    async def execute(self) -> DedupeResult:
        # Re-scan after each merge: a merge changes the survivor's thread but not its
        # identity, so reloading is the simplest correct way to find the next pair. The
        # guard caps iterations at the open count (each merge deletes one conversation).
        merged = 0
        guard = len(await self._conversations.list_open()) + 1
        while merged < guard:
            bundles = await self._load_open_bundles()
            pair = self._find_match(bundles)
            if pair is None:
                break
            survivor, donor = self._choose(*pair)
            await self._merge(survivor, donor)
            merged += 1
        return DedupeResult(merged=merged)

    async def _load_open_bundles(self) -> list[_Bundle]:
        bundles: list[_Bundle] = []
        for conv in await self._conversations.list_open():
            if conv.id is None:
                continue
            contact = await self._contacts.get(conv.contact_id)
            extraction = await self._extractions.get_by_conversation(conv.id)
            identity = build_identity(
                hiring_company=extraction.hiring_company if extraction else None,
                recruiter_company=extraction.recruiter_company if extraction else None,
                contact_email=contact.email if contact else None,
                role_title=extraction.role_title if extraction else None,
                recruiter_name=extraction.recruiter_name if extraction else None,
                job_url=extraction.job_url if extraction else None,
            )
            bundles.append(_Bundle(conv, contact, extraction, identity))
        return bundles

    @staticmethod
    def _find_match(bundles: list[_Bundle]) -> tuple[_Bundle, _Bundle] | None:
        for i in range(len(bundles)):
            for j in range(i + 1, len(bundles)):
                if is_same_opportunity(bundles[i].identity, bundles[j].identity):
                    return bundles[i], bundles[j]
        return None

    @staticmethod
    def _score(bundle: _Bundle) -> int:
        """Extraction richness — the more-named company/role wins the survivor slot."""
        e = bundle.extraction
        if e is None:
            return -1
        return sum(
            1 for v in (e.hiring_company, e.role_title, e.recruiter_company) if v
        )

    def _choose(self, a: _Bundle, b: _Bundle) -> tuple[_Bundle, _Bundle]:
        """(survivor, donor): the richer extraction survives; ties break to the older."""
        sa, sb = self._score(a), self._score(b)
        if sa != sb:
            return (a, b) if sa > sb else (b, a)
        a_at = a.conversation.created_at or _EPOCH
        b_at = b.conversation.created_at or _EPOCH
        return (a, b) if a_at <= b_at else (b, a)

    async def _merge(self, survivor: _Bundle, donor: _Bundle) -> None:
        s_id = survivor.conversation.id
        d_id = donor.conversation.id
        assert s_id is not None and d_id is not None
        moved = await self._messages.reassign_conversation(d_id, s_id)
        # The survivor was chosen as the richer extraction (see _choose), so it already
        # holds the company/role to keep; the donor's extraction drops with it. A later
        # re-analyze would refresh the survivor from the full, now-merged thread.
        thread = await self._messages.list_by_conversation(s_id)
        await self._conversations.update(
            replace(survivor.conversation, needs_response=compute_needs_response(thread))
        )
        # The DB cascade removes the donor (its already-moved messages stay; its
        # extraction / flags / brief / drafts / stage-events drop; staging SET NULL).
        await self._conversations.delete(d_id)
        logger.info(
            "dedupe.merge donor=%s -> survivor=%s moved_messages=%d", d_id, s_id, moved
        )
