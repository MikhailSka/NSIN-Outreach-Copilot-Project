"""Unit tests for the Gmail OAuth connect use cases (FR-02 / ADR-013).

The connect flow over the in-memory settings repo and a fake OAuth flow (no
Google). The OAuth client (id + secret) is configured via env and passed in — the
UI is a pure "Connect Gmail" button:
- StartGmailAuth builds the consent URL (needs the env client).
- CompleteGmailOAuth exchanges the code for a token and stores it (connected).
- DisconnectGmail clears the token.
"""

import pytest

from features.settings.application.use_cases.gmail_oauth import (
    CompleteGmailOAuth,
    DisconnectGmail,
    StartGmailAuth,
)
from features.settings.domain.models import LLMSettings
from shared.errors import ConfigurationError, ProviderError
from tests.fakes.settings_fakes import FakeGmailOAuthFlow, InMemorySettingsRepository

pytestmark = pytest.mark.asyncio

_REDIRECT = "http://localhost:8000/settings/gmail/callback"


class TestStartGmailAuth:
    def test_returns_auth_url_with_client(self) -> None:
        flow = FakeGmailOAuthFlow(auth_url="https://consent.example/auth")
        url = StartGmailAuth(flow).execute(
            client_id="id", client_secret="sec", redirect_uri=_REDIRECT
        )
        assert url == "https://consent.example/auth"

    def test_no_client_raises_configuration_error(self) -> None:
        flow = FakeGmailOAuthFlow()
        with pytest.raises(ConfigurationError):
            StartGmailAuth(flow).execute(
                client_id=None, client_secret=None, redirect_uri=_REDIRECT
            )


class TestCompleteGmailOAuth:
    async def test_exchanges_code_and_stores_token(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        flow = FakeGmailOAuthFlow(token_json='{"token": "t", "refresh_token": "r"}')
        await CompleteGmailOAuth(repo, flow).execute(
            client_id="id",
            client_secret="sec",
            code="auth-code-123",
            redirect_uri=_REDIRECT,
        )
        stored = await repo.get()
        assert stored is not None
        assert stored.gmail_token == '{"token": "t", "refresh_token": "r"}'
        assert flow.exchanged == ["auth-code-123"]

    async def test_no_client_raises_configuration_error(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        flow = FakeGmailOAuthFlow()
        with pytest.raises(ConfigurationError):
            await CompleteGmailOAuth(repo, flow).execute(
                client_id=None,
                client_secret=None,
                code="x",
                redirect_uri=_REDIRECT,
            )

    async def test_flow_error_propagates(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        flow = FakeGmailOAuthFlow(error="invalid_grant")
        with pytest.raises(ProviderError):
            await CompleteGmailOAuth(repo, flow).execute(
                client_id="id",
                client_secret="sec",
                code="x",
                redirect_uri=_REDIRECT,
            )


class TestDisconnectGmail:
    async def test_clears_token(self) -> None:
        repo = InMemorySettingsRepository(
            LLMSettings(gmail_token='{"token": "t"}')
        )
        await DisconnectGmail(repo).execute()
        stored = await repo.get()
        assert stored is not None
        assert stored.gmail_token is None

    async def test_preserves_sync_cursor(self) -> None:
        # Disconnect forgets ONLY the credential — the sync position survives, so a
        # reconnect resumes as "Fetch more" instead of a half-reset "Import history"
        # that the still-populated dedup ledger would make a no-op. A real clean slate
        # is the separate "Reset history" action.
        repo = InMemorySettingsRepository(
            LLMSettings(gmail_token='{"token": "t"}', gmail_poll_cursor="hist-123")
        )
        await DisconnectGmail(repo).execute()
        stored = await repo.get()
        assert stored is not None
        assert stored.gmail_token is None
        assert stored.gmail_poll_cursor == "hist-123"

    async def test_no_row_is_noop(self) -> None:
        repo = InMemorySettingsRepository(initial=None)
        await DisconnectGmail(repo).execute()
        assert await repo.get() is None
