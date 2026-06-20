"""Integration tests for FR-11 duplicate / already-contacted detection.

Drive the behaviour through the real ``POST /messages`` route + the
``outreach_test`` database (the ``api_client`` fixture overrides the LLM/web seams
with safe fakes, so the extract→research→draft pipeline degrades silently and the
conversation/message assertions stay stable).

Scenarios:
- A second message from the SAME ``sender_email`` attaches to the first
  conversation: the same id comes back, ``GET /conversations`` lists exactly one
  conversation, and ``GET /conversations/{id}`` shows BOTH messages verbatim, in
  ``sent_at`` order.
- A message from a DIFFERENT email opens a separate conversation (two total).
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _post(client: AsyncClient, body: str, **extra: object) -> str:
    resp = await client.post("/messages", json={"body": body, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()["conversation_id"]


# ---------------------------------------------------------------------------
# Same email → auto-attach to the existing conversation
# ---------------------------------------------------------------------------


class TestSameEmailAttaches:
    async def test_second_message_returns_same_conversation_id(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        first = await _post(api_client, "first", sender_email="rec@agency.com")
        second = await _post(api_client, "second", sender_email="rec@agency.com")
        assert second == first

    async def test_conversations_list_total_is_one(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _post(api_client, "first", sender_email="rec@agency.com")
        await _post(api_client, "second", sender_email="rec@agency.com")
        resp = await api_client.get("/conversations")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    async def test_detail_shows_both_messages(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        conv_id = await _post(api_client, "first", sender_email="rec@agency.com")
        await _post(api_client, "second", sender_email="rec@agency.com")
        resp = await api_client.get(f"/conversations/{conv_id}")
        assert resp.status_code == 200
        bodies = [m["body"] for m in resp.json()["messages"]]
        assert bodies == ["first", "second"]

    async def test_email_match_is_case_insensitive(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        first = await _post(api_client, "first", sender_email="rec@agency.com")
        second = await _post(api_client, "second", sender_email="REC@Agency.COM")
        assert second == first
        resp = await api_client.get("/conversations")
        assert resp.json()["total"] == 1

    async def test_both_messages_verbatim_multiline(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Internal newlines/tabs and odd spacing are preserved verbatim; intake
        # only trims the leading/trailing edges (FR-03), so the bodies below carry
        # no surrounding whitespace.
        first_body = "Hi Mikhail,\n\nFirst contact about a role.\n\tIndented line."
        second_body = "Following up —\n\nare you   still interested?\nLine three."
        conv_id = await _post(api_client, first_body, sender_email="rec@agency.com")
        await _post(api_client, second_body, sender_email="rec@agency.com")
        resp = await api_client.get(f"/conversations/{conv_id}")
        messages = resp.json()["messages"]
        assert messages[0]["body"] == first_body
        assert messages[1]["body"] == second_body


# ---------------------------------------------------------------------------
# Different email → a separate conversation
# ---------------------------------------------------------------------------


class TestDifferentEmailSeparates:
    async def test_different_email_opens_new_conversation(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        first = await _post(api_client, "first", sender_email="rec@agency.com")
        other = await _post(api_client, "other", sender_email="someone@else.com")
        assert other != first

    async def test_two_conversations_total(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        await _post(api_client, "first", sender_email="rec@agency.com")
        await _post(api_client, "other", sender_email="someone@else.com")
        resp = await api_client.get("/conversations")
        assert resp.json()["total"] == 2

    async def test_attach_then_separate_yields_two_conversations(
        self, api_client: AsyncClient, db_session: AsyncSession
    ) -> None:
        # Two from one recruiter (attach) + one from another (separate) → 2 total.
        await _post(api_client, "first", sender_email="rec@agency.com")
        await _post(api_client, "second", sender_email="rec@agency.com")
        await _post(api_client, "other", sender_email="someone@else.com")
        resp = await api_client.get("/conversations")
        assert resp.json()["total"] == 2
