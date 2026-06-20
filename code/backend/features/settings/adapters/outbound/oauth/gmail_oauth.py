"""Google OAuth2 adapter for the read-only Gmail connect flow (FR-02 / ADR-013).

Implements :class:`~features.settings.application.ports.outbound.GmailOAuthFlow`
with ``google-auth-oauthlib``. ``authorization_url`` builds the consent URL
(``access_type=offline`` + ``prompt=consent`` so Google returns a **refresh**
token, needed for unattended polling); ``exchange_code`` swaps the returned code
for the authorized-user token JSON (``Credentials.to_json()`` — token, refresh
token, client id/secret, token URI, scopes), which is what the Gmail adapter
later loads. Read-only scope only (ADR-007): the mailbox is never modified.

Errors are normalized to :class:`~shared.errors.ProviderError` so the use-case can
surface a clear "couldn't connect" message rather than an opaque Google error.
"""

from typing import Any

from shared.errors import ProviderError

_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
_TOKEN_URI = "https://oauth2.googleapis.com/token"


class GoogleGmailOAuthFlow:
    """Read-only Gmail OAuth2 authorization-code flow via google-auth-oauthlib."""

    def authorization_url(
        self, *, client_id: str, client_secret: str, redirect_uri: str
    ) -> str:
        flow = self._flow(client_id, client_secret, redirect_uri)
        try:
            url, _state = flow.authorization_url(
                access_type="offline",
                include_granted_scopes="true",
                prompt="consent",
            )
        except Exception as exc:  # noqa: BLE001 - normalize to ProviderError
            raise ProviderError(f"Could not build Google consent URL: {exc}") from exc
        return str(url)

    def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> str:
        flow = self._flow(client_id, client_secret, redirect_uri)
        try:
            flow.fetch_token(code=code)
            return str(flow.credentials.to_json())
        except Exception as exc:  # noqa: BLE001 - normalize to ProviderError
            raise ProviderError(f"Gmail authorization failed: {exc}") from exc

    @staticmethod
    def _flow(client_id: str, client_secret: str, redirect_uri: str) -> Any:
        from google_auth_oauthlib.flow import Flow

        client_config = {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": _AUTH_URI,
                "token_uri": _TOKEN_URI,
                "redirect_uris": [redirect_uri],
            }
        }
        flow = Flow.from_client_config(
            client_config, scopes=_SCOPES, redirect_uri=redirect_uri
        )
        # PKCE pairs a code_challenge (authorize) with a code_verifier (exchange),
        # but each call builds a fresh stateless Flow, so the verifier can't survive
        # the round trip. This is a confidential web client — the client_secret
        # authenticates the token exchange — so disable PKCE to keep the two calls
        # independent (ADR-013).
        flow.autogenerate_code_verifier = False
        return flow
