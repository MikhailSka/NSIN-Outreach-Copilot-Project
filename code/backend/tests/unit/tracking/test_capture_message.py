"""Unit tests for the CaptureMessage use case (FR-11 duplicate detection).

CaptureMessage is the attach-vs-new decision that sits in front of the tracker:

- **Strong key** — a normalized email that matches an existing contact WITH an
  open conversation → append the new message to that conversation (no new
  conversation), returning the EXISTING conversation id.
- **No open conversation** for the matched contact (e.g. it was closed) → open a
  new conversation.
- **Weak signal** — no email match but an existing contact has a near-identical
  name and an open conversation, and a suggester is wired → the suggester is asked
  to flag the just-opened conversation as a possible duplicate (advisory only; a
  NEW conversation is still opened).
- No email, or an unknown email → open a new conversation.

Depends only on the outbound ports + ``CreateConversation`` / ``AppendMessage``, so
it is unit-tested against the in-memory tracking fakes and a fake suggester.

Production module — does not exist yet (RED phase):
    ``features.tracking.application.use_cases.capture_message.CaptureMessage``.
"""

from datetime import UTC, datetime, timedelta

import pytest

from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.domain.models import Contact
from shared.db.enums import (
    Channel,
    ConversationStatus,
    Direction,
    MessageSource,
)
from tests.fakes.tracking_fakes import (
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryDuplicateSuggester,
    InMemoryMessageRepository,
    InMemoryStageEventRepository,
)

pytestmark = pytest.mark.asyncio

_NOW = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Test harness
# ---------------------------------------------------------------------------


class _Harness:
    """Bundles the fakes + the use-case under test for terse assertions."""

    def __init__(self, *, with_suggester: bool) -> None:
        self.contacts = InMemoryContactRepository()
        self.conversations = InMemoryConversationRepository()
        self.messages = InMemoryMessageRepository()
        self.stage_events = InMemoryStageEventRepository()
        self.suggester = InMemoryDuplicateSuggester() if with_suggester else None
        self.capture = CaptureMessage(
            contacts=self.contacts,
            conversations=self.conversations,
            append_message=AppendMessage(
                conversations=self.conversations, messages=self.messages
            ),
            create_conversation=CreateConversation(
                contacts=self.contacts,
                conversations=self.conversations,
                messages=self.messages,
                stage_events=self.stage_events,
            ),
            suggester=self.suggester,
        )

    async def execute(self, contact: Contact, **overrides: object):  # noqa: ANN201
        defaults: dict[str, object] = dict(
            contact=contact,
            channel=Channel.email,
            body="Hi, are you open to a new role?",
            sent_at=_NOW,
            source=MessageSource.paste,
        )
        defaults.update(overrides)
        return await self.capture.execute(**defaults)  # type: ignore[arg-type]


def _make(with_suggester: bool = False) -> _Harness:
    return _Harness(with_suggester=with_suggester)


# ---------------------------------------------------------------------------
# Email match + open conversation → attach (no new conversation)
# ---------------------------------------------------------------------------


class TestEmailMatchAttaches:
    async def test_returns_existing_conversation_id(self) -> None:
        h = _make()
        first = await h.execute(Contact(name="Alice", email="rec@agency.com"))
        again = await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        assert again == first

    async def test_no_new_conversation_created(self) -> None:
        h = _make()
        await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        assert h.conversations.count() == 1

    async def test_message_appended_to_existing_thread(self) -> None:
        h = _make()
        conv_id = await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        thread = await h.messages.list_by_conversation(conv_id)
        assert len(thread) == 2

    async def test_appended_message_is_inbound(self) -> None:
        h = _make()
        conv_id = await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        thread = await h.messages.list_by_conversation(conv_id)
        assert all(m.direction is Direction.inbound for m in thread)

    async def test_appended_body_stored_verbatim(self) -> None:
        h = _make()
        conv_id = await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Second\n\nmessage   verbatim.",
            sent_at=_NOW + timedelta(hours=1),
        )
        thread = await h.messages.list_by_conversation(conv_id)
        assert thread[-1].body == "Second\n\nmessage   verbatim."

    async def test_email_match_is_case_insensitive(self) -> None:
        h = _make()
        first = await h.execute(Contact(name="Alice", email="rec@agency.com"))
        again = await h.execute(
            Contact(name="Alice", email="REC@Agency.COM"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        assert again == first
        assert h.conversations.count() == 1

    async def test_no_contact_duplicated_on_attach(self) -> None:
        h = _make()
        await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Following up!",
            sent_at=_NOW + timedelta(hours=1),
        )
        assert h.contacts.count() == 1


# ---------------------------------------------------------------------------
# Email match but NO open conversation (closed) → new conversation
# ---------------------------------------------------------------------------


class TestEmailMatchNoOpenConversation:
    async def _seed_closed(self, h: _Harness, email: str) -> None:
        """Open then close the contact's only conversation."""
        from dataclasses import replace

        conv_id = await h.execute(Contact(name="Alice", email=email))
        conv = await h.conversations.get(conv_id)
        assert conv is not None
        await h.conversations.update(
            replace(conv, status=ConversationStatus.closed)
        )

    async def test_creates_new_conversation_when_existing_is_closed(self) -> None:
        h = _make()
        await self._seed_closed(h, "rec@agency.com")
        await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Re-engaging months later.",
            sent_at=_NOW + timedelta(days=90),
        )
        # One closed + one freshly opened.
        assert h.conversations.count() == 2

    async def test_returns_a_new_conversation_id(self) -> None:
        h = _make()
        await self._seed_closed(h, "rec@agency.com")
        new_id = await h.execute(
            Contact(name="Alice", email="rec@agency.com"),
            body="Re-engaging months later.",
            sent_at=_NOW + timedelta(days=90),
        )
        new_conv = await h.conversations.get(new_id)
        assert new_conv is not None
        assert new_conv.status is ConversationStatus.open


# ---------------------------------------------------------------------------
# Email present but unknown → new conversation
# ---------------------------------------------------------------------------


class TestUnknownEmail:
    async def test_unknown_email_opens_new_conversation(self) -> None:
        h = _make()
        await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Bob", email="someone-else@agency.com"),
            body="Different recruiter.",
        )
        assert h.conversations.count() == 2

    async def test_unknown_email_creates_its_own_contact(self) -> None:
        h = _make()
        await h.execute(Contact(name="Alice", email="rec@agency.com"))
        await h.execute(
            Contact(name="Bob", email="someone-else@agency.com"),
            body="Different recruiter.",
        )
        assert h.contacts.count() == 2


# ---------------------------------------------------------------------------
# No email → new conversation
# ---------------------------------------------------------------------------


class TestNoEmail:
    async def test_no_email_opens_new_conversation(self) -> None:
        h = _make()
        first = await h.execute(Contact(name="Alice", email=None))
        second = await h.execute(
            Contact(name="Alice", email=None), body="Another message."
        )
        assert first != second
        assert h.conversations.count() == 2

    async def test_no_email_never_attaches_even_with_same_name(self) -> None:
        # Two no-email contacts with the SAME name must not auto-attach (email is
        # the only strong key); each opens its own conversation.
        h = _make()
        await h.execute(Contact(name="Alice Recruiter", email=None))
        await h.execute(
            Contact(name="Alice Recruiter", email=None), body="Second."
        )
        assert h.conversations.count() == 2


# ---------------------------------------------------------------------------
# Fuzzy NAME match (no email match) → advisory suggestion, still NEW conversation
# ---------------------------------------------------------------------------


class TestFuzzyNameSuggestion:
    async def test_suggester_called_once_for_near_identical_name(self) -> None:
        h = _make(with_suggester=True)
        # Existing contact (different email so no strong match) with an OPEN conv.
        existing_id = await h.execute(
            Contact(name="Alice Recruiter", email="alice@first.com")
        )
        # New message: different email, near-identical name.
        new_id = await h.execute(
            Contact(name="Alise Recruiter", email="alise@second.com"),
            body="Possibly the same person.",
        )
        assert h.suggester is not None
        assert h.suggester.call_count == 1
        call = h.suggester.calls[0]
        assert call["conversation_id"] == new_id
        assert call["matched_conversation_id"] == existing_id

    async def test_suggestion_does_not_merge_still_two_conversations(self) -> None:
        h = _make(with_suggester=True)
        await h.execute(Contact(name="Alice Recruiter", email="alice@first.com"))
        await h.execute(
            Contact(name="Alise Recruiter", email="alise@second.com"),
            body="Possibly the same person.",
        )
        assert h.conversations.count() == 2

    async def test_matched_label_is_the_other_contact_name(self) -> None:
        h = _make(with_suggester=True)
        await h.execute(Contact(name="Alice Recruiter", email="alice@first.com"))
        await h.execute(
            Contact(name="Alise Recruiter", email="alise@second.com"),
            body="Possibly the same person.",
        )
        assert h.suggester is not None
        assert h.suggester.calls[0]["matched_label"] == "Alice Recruiter"

    async def test_no_suggestion_for_dissimilar_name(self) -> None:
        h = _make(with_suggester=True)
        await h.execute(Contact(name="Alice Recruiter", email="alice@first.com"))
        await h.execute(
            Contact(name="Zygmunt Brzeczyszczykiewicz", email="z@second.com"),
            body="Totally different person.",
        )
        assert h.suggester is not None
        assert h.suggester.call_count == 0

    async def test_no_suggestion_when_candidate_has_no_open_conversation(
        self,
    ) -> None:
        from dataclasses import replace

        h = _make(with_suggester=True)
        # Existing similar-name contact, but its conversation is closed.
        existing_id = await h.execute(
            Contact(name="Alice Recruiter", email="alice@first.com")
        )
        existing = await h.conversations.get(existing_id)
        assert existing is not None
        await h.conversations.update(
            replace(existing, status=ConversationStatus.closed)
        )

        await h.execute(
            Contact(name="Alise Recruiter", email="alise@second.com"),
            body="Similar name but the other thread is closed.",
        )
        assert h.suggester is not None
        assert h.suggester.call_count == 0

    async def test_fuzzy_path_without_suggester_does_not_error(self) -> None:
        # No suggester wired: a near-identical name must simply open a new
        # conversation with no error and no suggestion side effect.
        h = _make(with_suggester=False)
        await h.execute(Contact(name="Alice Recruiter", email="alice@first.com"))
        new_id = await h.execute(
            Contact(name="Alise Recruiter", email="alise@second.com"),
            body="Possibly the same person.",
        )
        assert new_id is not None
        assert h.conversations.count() == 2

    async def test_does_not_suggest_against_the_just_used_contact(self) -> None:
        # Unknown email + a brand-new name → the only contact in the repo after
        # creation is the one we just used; it must be excluded, so no suggestion.
        h = _make(with_suggester=True)
        await h.execute(
            Contact(name="Brand New Person", email="brand@new.com"),
            body="First contact ever.",
        )
        assert h.suggester is not None
        assert h.suggester.call_count == 0
