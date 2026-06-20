"""Unit tests for the IngestPaste use case (FR-03).

Tests cover:
- Valid body → calls the creator exactly once with source=MessageSource.paste.
- Default channel is Channel.linkedin when not supplied.
- Returns the UUID returned by the creator (threading the id through).
- Whitespace-only body → raises ValidationError; creator is NOT called.
- Explicit channel=Channel.email is forwarded to the creator.
- sender_name and sender_email are forwarded to the creator.
- job_url is accepted but NOT forwarded to the creator (pipeline consumes it later).
- None sender_name/sender_email are forwarded as None (not omitted).
"""

import pytest

from features.intake.application.use_cases.ingest_paste import IngestPaste
from shared.db.enums import Channel, MessageSource
from shared.errors import ValidationError
from tests.fakes.intake_fakes import FakeConversationCreator

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_use_case() -> tuple[IngestPaste, FakeConversationCreator]:
    creator = FakeConversationCreator()
    uc = IngestPaste(creator=creator)
    return uc, creator


# ---------------------------------------------------------------------------
# Happy path — basic invocation
# ---------------------------------------------------------------------------


class TestIngestPasteHappyPath:
    async def test_returns_uuid(self) -> None:
        uc, creator = _make_use_case()
        result = await uc.execute(body="Hi Mikhail, we have a role for you.")
        assert result == creator.fixed_id

    async def test_calls_creator_exactly_once(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hi Mikhail, we have a role for you.")
        assert creator.call_count == 1

    async def test_source_is_always_paste(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Some recruiter message.")
        assert creator.last_call is not None
        assert creator.last_call["source"] is MessageSource.paste

    async def test_default_channel_is_linkedin(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Some message.")
        assert creator.last_call is not None
        assert creator.last_call["channel"] is Channel.linkedin

    async def test_body_is_forwarded_stripped(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="  Hello recruiter.  ")
        assert creator.last_call is not None
        assert creator.last_call["body"] == "Hello recruiter."

    async def test_body_internal_whitespace_preserved(self) -> None:
        body = "Hi Mikhail,\n\nWe have a role at Globex.\n\tPlease reply."
        uc, creator = _make_use_case()
        await uc.execute(body=body)
        assert creator.last_call is not None
        assert creator.last_call["body"] == body.strip()


# ---------------------------------------------------------------------------
# Whitespace / empty body → ValidationError, creator NOT called
# ---------------------------------------------------------------------------


class TestIngestPasteEmptyBody:
    async def test_empty_string_raises_validation_error(self) -> None:
        uc, creator = _make_use_case()
        with pytest.raises(ValidationError):
            await uc.execute(body="")
        assert creator.call_count == 0

    async def test_whitespace_only_raises_validation_error(self) -> None:
        uc, creator = _make_use_case()
        with pytest.raises(ValidationError):
            await uc.execute(body="   \n\t   ")
        assert creator.call_count == 0

    async def test_creator_not_called_on_empty(self) -> None:
        uc, creator = _make_use_case()
        try:
            await uc.execute(body="")
        except ValidationError:
            pass
        assert creator.call_count == 0

    async def test_creator_not_called_on_whitespace(self) -> None:
        uc, creator = _make_use_case()
        try:
            await uc.execute(body="\n\n\n")
        except ValidationError:
            pass
        assert creator.call_count == 0


# ---------------------------------------------------------------------------
# Explicit channel override
# ---------------------------------------------------------------------------


class TestIngestPasteChannelOverride:
    async def test_explicit_email_channel_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello from email.", channel=Channel.email)
        assert creator.last_call is not None
        assert creator.last_call["channel"] is Channel.email

    async def test_explicit_other_channel_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", channel=Channel.other)
        assert creator.last_call is not None
        assert creator.last_call["channel"] is Channel.other

    async def test_explicit_linkedin_channel_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", channel=Channel.linkedin)
        assert creator.last_call is not None
        assert creator.last_call["channel"] is Channel.linkedin


# ---------------------------------------------------------------------------
# Optional sender fields passed through
# ---------------------------------------------------------------------------


class TestIngestPasteSenderFields:
    async def test_sender_name_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", sender_name="Alice Recruiter")
        assert creator.last_call is not None
        assert creator.last_call["sender_name"] == "Alice Recruiter"

    async def test_sender_email_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", sender_email="alice@agency.com")
        assert creator.last_call is not None
        assert creator.last_call["sender_email"] == "alice@agency.com"

    async def test_both_sender_fields_forwarded_together(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(
            body="Hello.",
            sender_name="Bob Smith",
            sender_email="bob@corp.com",
        )
        assert creator.last_call is not None
        assert creator.last_call["sender_name"] == "Bob Smith"
        assert creator.last_call["sender_email"] == "bob@corp.com"

    async def test_sender_name_none_forwarded_as_none(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", sender_name=None)
        assert creator.last_call is not None
        assert creator.last_call["sender_name"] is None

    async def test_sender_email_none_forwarded_as_none(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", sender_email=None)
        assert creator.last_call is not None
        assert creator.last_call["sender_email"] is None

    async def test_defaults_sender_fields_to_none_when_omitted(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.")
        assert creator.last_call is not None
        assert creator.last_call["sender_name"] is None
        assert creator.last_call["sender_email"] is None


# ---------------------------------------------------------------------------
# job_url accepted but NOT passed to creator
# ---------------------------------------------------------------------------


class TestIngestPasteJobUrl:
    async def test_job_url_accepted_does_not_raise(self) -> None:
        uc, creator = _make_use_case()
        # Should complete without error even though job_url is provided.
        result = await uc.execute(
            body="Hello.", job_url="https://linkedin.com/jobs/view/12345"
        )
        assert result == creator.fixed_id

    async def test_job_url_not_forwarded_to_creator(self) -> None:
        """The pipeline consumes job_url later (FR-06); creator must not receive it."""
        uc, creator = _make_use_case()
        await uc.execute(
            body="Hello.", job_url="https://linkedin.com/jobs/view/12345"
        )
        assert creator.last_call is not None
        assert "job_url" not in creator.last_call

    async def test_job_url_none_also_not_forwarded(self) -> None:
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", job_url=None)
        assert creator.last_call is not None
        assert "job_url" not in creator.last_call


# ---------------------------------------------------------------------------
# sent_at is a UTC datetime (structural check via the fake)
# ---------------------------------------------------------------------------


class TestIngestPasteSentAt:
    async def test_sent_at_is_passed_to_creator(self) -> None:
        from datetime import UTC, datetime

        uc, creator = _make_use_case()
        await uc.execute(body="Hello.")
        assert creator.last_call is not None
        sent_at = creator.last_call["sent_at"]
        # Must be a timezone-aware datetime in UTC.
        assert isinstance(sent_at, datetime)
        assert sent_at.tzinfo is UTC or str(sent_at.tzinfo) == "UTC"

    async def test_no_message_date_defaults_to_now(self) -> None:
        from datetime import UTC, datetime

        before = datetime.now(UTC)
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.")
        after = datetime.now(UTC)
        assert creator.last_call is not None
        sent_at = creator.last_call["sent_at"]
        # Absent message_date → sent_at is "now" (within the call window).
        assert before <= sent_at <= after


# ---------------------------------------------------------------------------
# message_date (FR-03) → maps to the captured sent_at (event date)
# ---------------------------------------------------------------------------


class TestIngestPasteMessageDate:
    async def test_past_message_date_becomes_sent_at(self) -> None:
        from datetime import UTC, datetime

        past = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
        uc, creator = _make_use_case()
        await uc.execute(body="An older pasted message.", message_date=past)
        assert creator.last_call is not None
        # The chosen date is the message's real source date (orders/buckets under it).
        assert creator.last_call["sent_at"] == past

    async def test_naive_message_date_is_treated_as_utc(self) -> None:
        from datetime import UTC, datetime

        naive = datetime(2026, 2, 20, 12, 0)  # no tzinfo
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", message_date=naive)
        assert creator.last_call is not None
        sent_at = creator.last_call["sent_at"]
        assert sent_at == naive.replace(tzinfo=UTC)
        assert sent_at.tzinfo is UTC

    async def test_date_only_midnight_is_preserved(self) -> None:
        from datetime import UTC, datetime

        # A bare calendar date (the API's date picker) arrives as midnight UTC.
        day = datetime(2026, 3, 10, 0, 0, tzinfo=UTC)
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", message_date=day)
        assert creator.last_call is not None
        assert creator.last_call["sent_at"] == day

    async def test_aware_non_utc_message_date_normalized_to_utc(self) -> None:
        from datetime import UTC, datetime, timedelta, timezone

        # 10:00 at UTC+2 is 08:00 UTC — ordering must be in a single, consistent zone.
        plus_two = timezone(timedelta(hours=2))
        aware = datetime(2026, 2, 1, 10, 0, tzinfo=plus_two)
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", message_date=aware)
        assert creator.last_call is not None
        sent_at = creator.last_call["sent_at"]
        assert sent_at == datetime(2026, 2, 1, 8, 0, tzinfo=UTC)
        assert sent_at.tzinfo is UTC

    async def test_far_future_message_date_rejected(self) -> None:
        from datetime import UTC, datetime, timedelta

        future = datetime.now(UTC) + timedelta(days=30)
        uc, creator = _make_use_case()
        with pytest.raises(ValidationError):
            await uc.execute(body="Hello.", message_date=future)
        assert creator.call_count == 0

    async def test_small_future_skew_accepted(self) -> None:
        from datetime import UTC, datetime, timedelta

        # A few minutes ahead (clock skew / TZ rounding) is fine, not a typo.
        skewed = datetime.now(UTC) + timedelta(minutes=5)
        uc, creator = _make_use_case()
        await uc.execute(body="Hello.", message_date=skewed)
        assert creator.last_call is not None
        assert creator.last_call["sent_at"] == skewed
