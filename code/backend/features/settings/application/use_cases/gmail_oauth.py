"""Gmail OAuth connect use cases (FR-02 / ADR-013).

The UI-driven read-only Gmail connect flow. The OAuth **client** (id + secret) is
configured once via the environment (a Google Cloud "Web application" client), so
the UI is a pure "Connect Gmail" button — the client is passed in here, never
pasted or stored. Only the per-user **token** is stored, on the settings row:

- **StartGmailAuth** — build the Google consent URL the browser is redirected to.
- **CompleteGmailOAuth** — exchange the returned ``code`` for the authorized-user
  token JSON (access + refresh) and store it: this is the "connected" state.
- **DisconnectGmail** — clear the stored token.

The Google calls go through the ``GmailOAuthFlow`` port, so the suite drives them
with an in-memory fake and never talks to Google. The blocking token exchange runs
in a worker thread.
"""

import asyncio
from dataclasses import replace
from functools import partial

from features.settings.application.ports.outbound import (
    GmailOAuthFlow,
    SettingsRepository,
)
from features.settings.application.use_cases.get_settings import GetSettings
from shared.errors import ConfigurationError

_NO_CLIENT = (
    "Gmail OAuth client is not configured; set GMAIL_OAUTH_CLIENT_ID / "
    "GMAIL_OAUTH_CLIENT_SECRET in the environment."
)


def _require_client(client_id: str | None, client_secret: str | None) -> tuple[str, str]:
    if not (client_id and client_secret):
        raise ConfigurationError(_NO_CLIENT)
    return client_id, client_secret


class StartGmailAuth:
    """Build the Google consent URL from the env-configured OAuth client."""

    def __init__(self, flow: GmailOAuthFlow) -> None:
        self._flow = flow

    def execute(
        self, *, client_id: str | None, client_secret: str | None, redirect_uri: str
    ) -> str:
        cid, secret = _require_client(client_id, client_secret)
        return self._flow.authorization_url(
            client_id=cid, client_secret=secret, redirect_uri=redirect_uri
        )


class CompleteGmailOAuth:
    """Exchange the consent ``code`` for a token and store it (the connected state)."""

    def __init__(self, settings: SettingsRepository, flow: GmailOAuthFlow) -> None:
        self._settings = settings
        self._flow = flow

    async def execute(
        self,
        *,
        client_id: str | None,
        client_secret: str | None,
        code: str,
        redirect_uri: str,
    ) -> None:
        cid, secret = _require_client(client_id, client_secret)
        # The token exchange is a blocking network call — run it off the loop.
        token_json = await asyncio.to_thread(
            partial(
                self._flow.exchange_code,
                client_id=cid,
                client_secret=secret,
                redirect_uri=redirect_uri,
                code=code,
            )
        )
        current = await self._settings.get() or await GetSettings(self._settings).execute()
        await self._settings.upsert(replace(current, gmail_token=token_json))


class DisconnectGmail:
    """Clear ONLY the stored Gmail token — disconnect forgets the credential, not the
    sync position.

    Supersedes ADR-014's "clear the cursor too": clearing the cursor flipped the dashboard
    back to the "Import history" prompt while the ``imported_email`` dedup ledger stayed
    populated, so a re-import found everything already seen and finished instantly (a
    half-reset). Keeping the cursor (and the dedup) means a reconnect RESUMES coherently
    as "Fetch more" — the two signals (``bool(gmail_poll_cursor)`` and the dedup) stay in
    agreement. A deliberate clean slate is a separate, explicit action: "Reset history"
    (``orchestrator.reset_history``) clears conversations + contacts + the dedup + the
    cursor together, with no risk of re-importing duplicates over surviving conversations.
    """

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def execute(self) -> None:
        current = await self._settings.get()
        if current is None:
            return
        await self._settings.upsert(replace(current, gmail_token=None))
