"""Integration tests for the FR-03 manual paste intake API.

Uses the ``api_client`` + ``db_session`` fixtures from this module's conftest
(each test runs inside a rolled-back transaction so writes never bleed).

Scenarios:
- POST /messages with a valid multi-line body → 201 with a conversation_id UUID.
- POST /messages then GET /conversations/{id} → thread body verbatim, stage==new,
  needs_response==true, channel defaults to linkedin.
- POST /messages with empty/whitespace body → 422.
- POST /messages with source="email" → created conversation has channel=="email".
- POST /messages with sender_email → conversation can be retrieved by id.
"""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.asyncio(loop_scope="session")

# ---------------------------------------------------------------------------
# POST /messages → 201 created
# ---------------------------------------------------------------------------


class TestPostMessageCreated:
    async def test_valid_paste_returns_201(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={
                "body": "Hi Mikhail,\n\nWe have an exciting role at Globex Corp.\nPlease reach out.",
                "sender_email": "rec@agency.com",
            },
        )
        assert response.status_code == 201

    async def test_valid_paste_returns_conversation_id(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={
                "body": "Hi Mikhail,\n\nWe have an exciting role at Globex Corp.\nPlease reach out.",
                "sender_email": "rec@agency.com",
            },
        )
        data = response.json()
        assert "conversation_id" in data

    async def test_conversation_id_is_valid_uuid(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={"body": "Hello, we have a role for you."},
        )
        data = response.json()
        # Must not raise; UUID() validates the format.
        UUID(data["conversation_id"])

    async def test_minimal_body_only_returns_201(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={"body": "Short message."},
        )
        assert response.status_code == 201


# ---------------------------------------------------------------------------
# POST /messages then GET /conversations/{id} — thread verification
# ---------------------------------------------------------------------------


class TestPostMessageThenGetConversation:
    async def _post_and_get(
        self,
        api_client: AsyncClient,
        body: str,
        **extra: object,
    ) -> tuple[str, dict]:
        payload: dict = {"body": body, **extra}
        post_resp = await api_client.post("/messages", json=payload)
        assert post_resp.status_code == 201
        conv_id = post_resp.json()["conversation_id"]
        get_resp = await api_client.get(f"/conversations/{conv_id}")
        assert get_resp.status_code == 200
        return conv_id, get_resp.json()

    async def test_message_body_verbatim(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        paste_text = (
            "Hi Mikhail,\n\n"
            "We have an exciting senior engineering role at Globex Corp.\n"
            "The position is fully remote with a competitive package.\n"
            "Please let me know if you're interested!"
        )
        _, data = await self._post_and_get(
            api_client, paste_text, sender_email="rec@agency.com"
        )
        assert len(data["messages"]) == 1
        assert data["messages"][0]["body"] == paste_text

    async def test_stage_is_new(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        _, data = await self._post_and_get(api_client, "Hello, recruiter message.")
        assert data["conversation"]["stage"] == "new"

    async def test_needs_response_is_true(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        _, data = await self._post_and_get(api_client, "Hello, recruiter message.")
        assert data["conversation"]["needs_response"] is True

    async def test_default_channel_is_linkedin(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # No 'source' provided — must default to linkedin.
        _, data = await self._post_and_get(api_client, "Hello, recruiter message.")
        assert data["conversation"]["channel"] == "linkedin"

    async def test_get_returns_exactly_one_message(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        _, data = await self._post_and_get(api_client, "One message only.")
        assert len(data["messages"]) == 1

    async def test_conversation_id_in_response_matches_get(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id, data = await self._post_and_get(api_client, "Hello.")
        assert data["conversation"]["id"] == conv_id


# ---------------------------------------------------------------------------
# POST /messages with source="email" → channel=="email"
# ---------------------------------------------------------------------------


class TestPostMessageEmailChannel:
    async def test_email_source_creates_email_channel_conversation(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        post_resp = await api_client.post(
            "/messages",
            json={"body": "Hi, email channel message.", "source": "email"},
        )
        assert post_resp.status_code == 201
        conv_id = post_resp.json()["conversation_id"]

        get_resp = await api_client.get(f"/conversations/{conv_id}")
        assert get_resp.status_code == 200
        data = get_resp.json()
        assert data["conversation"]["channel"] == "email"

    async def test_other_source_creates_other_channel_conversation(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        post_resp = await api_client.post(
            "/messages",
            json={"body": "Hi, other channel message.", "source": "other"},
        )
        assert post_resp.status_code == 201
        conv_id = post_resp.json()["conversation_id"]

        get_resp = await api_client.get(f"/conversations/{conv_id}")
        assert get_resp.status_code == 200
        data = get_resp.json()
        assert data["conversation"]["channel"] == "other"


# ---------------------------------------------------------------------------
# POST /messages — empty / whitespace body → 422
# ---------------------------------------------------------------------------


class TestPostMessageValidation:
    async def test_empty_body_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post("/messages", json={"body": ""})
        assert response.status_code == 422

    async def test_whitespace_only_body_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post("/messages", json={"body": "   \n\t  "})
        assert response.status_code == 422

    async def test_newline_only_body_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post("/messages", json={"body": "\n\n\n"})
        assert response.status_code == 422

    async def test_missing_body_field_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Pydantic will reject a request without the required 'body' field.
        response = await api_client.post("/messages", json={"sender_name": "Alice"})
        assert response.status_code == 422

    async def test_empty_body_does_not_create_conversation(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """Verify no conversation is accidentally created for invalid input."""
        response = await api_client.post("/messages", json={"body": ""})
        assert response.status_code == 422
        # No conversation_id in the error response.
        assert "conversation_id" not in response.json()


# ---------------------------------------------------------------------------
# POST /messages with optional sender fields
# ---------------------------------------------------------------------------


class TestPostMessageSenderFields:
    async def test_sender_email_accepted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={"body": "Hello.", "sender_email": "rec@agency.com"},
        )
        assert response.status_code == 201

    async def test_sender_name_accepted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={"body": "Hello.", "sender_name": "Alice Recruiter"},
        )
        assert response.status_code == 201

    async def test_job_url_accepted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={
                "body": "Hello.",
                "job_url": "https://linkedin.com/jobs/view/99999999",
            },
        )
        assert response.status_code == 201

    async def test_all_optional_fields_accepted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        response = await api_client.post(
            "/messages",
            json={
                "body": "Hi Mikhail, great opportunity.",
                "source": "linkedin",
                "sender_name": "Carol Smith",
                "sender_email": "carol@talent.com",
                "job_url": "https://linkedin.com/jobs/view/123",
            },
        )
        assert response.status_code == 201


# ---------------------------------------------------------------------------
# POST /messages with message_date (FR-03) → maps to message.sent_at
# ---------------------------------------------------------------------------


class TestPostMessageDate:
    async def _post_and_thread(
        self, api_client: AsyncClient, **payload: object
    ) -> dict:
        post_resp = await api_client.post("/messages", json={"body": "Hi.", **payload})
        assert post_resp.status_code == 201, post_resp.text
        conv_id = post_resp.json()["conversation_id"]
        get_resp = await api_client.get(f"/conversations/{conv_id}")
        assert get_resp.status_code == 200
        return get_resp.json()

    async def test_past_message_date_becomes_message_sent_at(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # A back-dated paste: message.sent_at must equal the chosen date, not "now",
        # so it orders/buckets under its real date (FR-03 / FR-09).
        from datetime import UTC, datetime

        data = await self._post_and_thread(
            api_client, message_date="2026-01-15T09:30:00Z"
        )
        sent_at = datetime.fromisoformat(data["messages"][0]["sent_at"])
        assert sent_at == datetime(2026, 1, 15, 9, 30, tzinfo=UTC)

    async def test_date_only_message_date_accepted(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # The date picker sends a bare calendar date → coerced to midnight UTC.
        from datetime import UTC, datetime

        data = await self._post_and_thread(api_client, message_date="2026-02-20")
        sent_at = datetime.fromisoformat(data["messages"][0]["sent_at"])
        assert sent_at == datetime(2026, 2, 20, 0, 0, tzinfo=UTC)

    async def test_no_message_date_defaults_to_now(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        from datetime import UTC, datetime

        before = datetime.now(UTC)
        data = await self._post_and_thread(api_client)
        after = datetime.now(UTC)
        sent_at = datetime.fromisoformat(data["messages"][0]["sent_at"])
        # Absent message_date → sent_at ≈ now (within the request window, small slack).
        from datetime import timedelta

        assert before - timedelta(seconds=5) <= sent_at <= after + timedelta(seconds=5)

    async def test_far_future_message_date_returns_422(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        from datetime import UTC, datetime, timedelta

        future = (datetime.now(UTC) + timedelta(days=30)).isoformat()
        response = await api_client.post(
            "/messages", json={"body": "Hi.", "message_date": future}
        )
        assert response.status_code == 422
