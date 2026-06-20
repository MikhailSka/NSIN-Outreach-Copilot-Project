"""Unit tests for DedupeConversations (FR-11 identity merge) over the in-memory fakes.

Reproduces the two real split cases — an ALTEN role across the recruiter's address +
the erecruiter.pl ATS, and Wonderful.ai across two techtree.dev senders — and the
safety cases that must NOT merge (different company, different roles at one company).
"""

from datetime import UTC, datetime, timedelta

import pytest

from features.extraction.domain.models import Extraction
from features.tracking.domain.models import Contact, Conversation, Message
from orchestrator.dedupe import DedupeConversations
from shared.db.enums import Channel, Direction, MessageSource
from tests.fakes.extraction_fakes import InMemoryExtractionRepository
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryMessageRepository,
)

pytestmark = pytest.mark.asyncio

_T0 = datetime(2026, 6, 10, tzinfo=UTC)


class _Repos:
    def __init__(self) -> None:
        self.conversations = InMemoryConversationRepository()
        self.messages = InMemoryMessageRepository()
        self.contacts = InMemoryContactRepository()
        self.extractions = InMemoryExtractionRepository()

    def use_case(self) -> DedupeConversations:
        return DedupeConversations(
            self.conversations, self.messages, self.contacts, self.extractions
        )


async def _add(
    repos: _Repos,
    *,
    email: str,
    body: str,
    sent_at: datetime,
    hiring: str | None = None,
    recruiter: str | None = None,
    role: str | None = None,
    name: str | None = None,
    url: str | None = None,
) -> Conversation:
    contact = await repos.contacts.add(Contact(email=email, name=name))
    assert contact.id is not None
    conv = await repos.conversations.add(Conversation(contact_id=contact.id))
    assert conv.id is not None
    await repos.messages.add(
        Message(
            conversation_id=conv.id,
            direction=Direction.inbound,
            channel=Channel.email,
            body=body,
            source=MessageSource.email,
            sent_at=sent_at,
            external_id=f"ext-{email}-{body}",
        )
    )
    await repos.extractions.upsert(
        Extraction(
            conversation_id=conv.id,
            source_message_id=None,
            hiring_company=hiring,
            recruiter_company=recruiter,
            role_title=role,
            recruiter_name=name,
            job_url=url,
            summary="",
        )
    )
    return conv


class TestDedupeMerges:
    async def test_merges_alten_split_across_company_and_ats(self) -> None:
        repos = _Repos()
        await _add(
            repos,
            email="julia.kazmierczyk@alten.com",
            body="A1",
            sent_at=_T0,
            hiring="Bank Millennium",
            recruiter="ALTEN",
            role="Architekt",
        )
        await _add(
            repos,
            email="system@konto.erecruiter.pl",
            body="B1",
            sent_at=_T0 + timedelta(days=2),
            hiring="ALTEN Polska",
            role="Architekt",
        )

        result = await repos.use_case().execute()

        assert result.merged == 1
        assert repos.conversations.count() == 1
        survivor = repos.conversations.all_conversations()[0]
        assert survivor.id is not None
        assert len(await repos.messages.list_by_conversation(survivor.id)) == 2

    async def test_merges_wonderful_split_by_sender_domain(self) -> None:
        repos = _Repos()
        await _add(
            repos,
            email="noreply@techtree.dev",
            body="A1",
            sent_at=_T0,
            hiring="Wonderful.ai",
            role="Forward Deployed Engineer",
        )
        await _add(
            repos,
            email="mac@techtree.dev",
            body="B1",
            sent_at=_T0 + timedelta(days=1),
            hiring="Wonderful",
            role=None,
        )

        result = await repos.use_case().execute()

        assert result.merged == 1
        assert repos.conversations.count() == 1

    async def test_survivor_keeps_the_richer_extraction(self) -> None:
        repos = _Repos()
        # The richer extraction (company + role) must survive over the sparse one.
        await _add(
            repos,
            email="noreply@techtree.dev",
            body="rich",
            sent_at=_T0,
            hiring="Wonderful.ai",
            role="Forward Deployed Engineer",
        )
        await _add(
            repos, email="mac@techtree.dev", body="sparse", sent_at=_T0, hiring="Wonderful"
        )

        await repos.use_case().execute()

        survivor = repos.conversations.all_conversations()[0]
        assert survivor.id is not None
        extraction = await repos.extractions.get_by_conversation(survivor.id)
        assert extraction is not None
        assert extraction.role_title == "Forward Deployed Engineer"


class TestDedupeDoesNotOverMerge:
    async def test_different_companies_stay_separate(self) -> None:
        repos = _Repos()
        await _add(repos, email="x@acme.com", body="A", sent_at=_T0, hiring="Acme", role="Eng")
        await _add(
            repos, email="y@globex.com", body="B", sent_at=_T0, hiring="Globex", role="Eng"
        )

        result = await repos.use_case().execute()

        assert result.merged == 0
        assert repos.conversations.count() == 2

    async def test_different_roles_same_company_stay_separate(self) -> None:
        repos = _Repos()
        await _add(
            repos, email="hr@acme.com", body="A", sent_at=_T0, hiring="Acme", role="Backend Engineer"
        )
        await _add(
            repos, email="hr2@acme.com", body="B", sent_at=_T0, hiring="Acme", role="Data Scientist"
        )

        result = await repos.use_case().execute()

        assert result.merged == 0
        assert repos.conversations.count() == 2


class TestDedupeIdempotent:
    async def test_second_pass_merges_nothing(self) -> None:
        repos = _Repos()
        await _add(
            repos,
            email="julia@alten.com",
            body="A1",
            sent_at=_T0,
            hiring="ALTEN",
            role="Architekt",
        )
        await _add(
            repos,
            email="system@konto.erecruiter.pl",
            body="B1",
            sent_at=_T0 + timedelta(days=2),
            hiring="ALTEN Polska",
            role="Architekt",
        )

        assert (await repos.use_case().execute()).merged == 1
        assert (await repos.use_case().execute()).merged == 0
