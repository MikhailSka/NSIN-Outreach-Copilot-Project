"""Outbound port for the settings feature (hexagonal boundary, ADR-003).

The ``SettingsRepository`` Protocol is the contract the application layer depends
on. The Postgres adapter in ``adapters/outbound`` implements it, and the
in-memory fake in ``tests/fakes`` implements it for unit tests. Every signature
speaks **only** the domain ``LLMSettings`` — never an ORM model or an
``AsyncSession``.

``@runtime_checkable`` mirrors ``shared/llm/port.py`` and the other feature ports
so adapters can be asserted against the Protocol in tests.
"""

from collections.abc import AsyncIterator
from typing import Any, Protocol, runtime_checkable

from features.settings.domain.models import LLMSettings


@runtime_checkable
class SettingsRepository(Protocol):
    """Persistence for the single runtime LLM-settings row (SET-1)."""

    async def get(self) -> LLMSettings | None:
        """Return the stored settings, or ``None`` when nothing is saved yet."""
        ...

    async def upsert(self, settings: LLMSettings) -> LLMSettings:
        """Insert or replace the single settings row; return the persisted value."""
        ...


@runtime_checkable
class ModelCatalog(Protocol):
    """Read-only model discovery + Ollama model download (SET-2).

    Distinct from the generate-time ``LLMProvider`` port: listing models and
    pulling a local model are catalog concerns, not text generation. Each method
    takes only the credential the provider needs and raises on failure (the
    use-case catches and reports a structured result). The httpx adapter
    implements it against the live provider APIs; an in-memory fake implements it
    for unit tests so the suite never touches the network.
    """

    async def list_ollama_models(self, base_url: str) -> list[str]:
        """Installed Ollama tags via ``GET {base_url}/api/tags``."""
        ...

    async def pull_ollama_model(self, base_url: str, model: str) -> None:
        """Download a model into the running Ollama via ``POST {base_url}/api/pull``."""
        ...

    def pull_ollama_model_stream(
        self, base_url: str, model: str
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream a model pull, yielding each Ollama progress event (SET-2 / FR-14).

        The streaming sibling of :meth:`pull_ollama_model` for the background pull +
        progress-polling path: yields one dict per Ollama event — a status line
        (``{"status", "digest", "total", "completed"}``), a final
        ``{"status": "success"}``, or an error ``{"error": "..."}``. Declared with a
        plain ``def`` returning an :class:`~collections.abc.AsyncIterator` (the
        async-generator signature) so an ``async for`` consumes it. Raises on a
        non-2xx response; the start use-case catches and records the failure.
        """
        ...

    async def remove_ollama_model(self, base_url: str, model: str) -> None:
        """Delete an installed model from Ollama via ``DELETE {base_url}/api/delete``.

        The mirror of :meth:`pull_ollama_model` (FR-18 / FR-16): reclaims disk and
        drops the tag from the discovery list. Raises on failure (unknown tag, host
        unreachable); the use-case turns that into a structured result.
        """
        ...

    async def list_gemini_models(self, api_key: str) -> list[str]:
        """Gemini model ids supporting ``generateContent`` via ``GET /v1beta/models``."""
        ...


@runtime_checkable
class OllamaEngine(Protocol):
    """Controls the local Ollama engine container (SET-2 "Start Ollama" button).

    The backend runs in a container and cannot launch the host's ``ollama serve``
    process, but — given Docker access — it CAN boot the bundled Ollama container.
    The Docker adapter implements this; an in-memory fake implements it for tests.
    """

    async def ensure_running(self, *, use_gpu: bool) -> str:
        """Ensure the bundled Ollama container is running; return its base URL.

        ``use_gpu`` selects the compute device (SET-2): True reserves the host
        NVIDIA GPU, False starts it with no device request (CPU inference). An
        existing container started on a *different* device is recreated so the
        choice always takes effect.
        """
        ...


@runtime_checkable
class GmailOAuthFlow(Protocol):
    """Google OAuth2 authorization-code flow for read-only Gmail (FR-02 / ADR-013).

    Two steps of the consent flow: build the Google consent URL the user is sent
    to, and exchange the returned ``code`` for the authorized-user token JSON
    (access + refresh token, embedding the client). The real adapter uses
    ``google-auth-oauthlib``; an in-memory fake implements it for tests so the
    suite never talks to Google.
    """

    def authorization_url(
        self, *, client_id: str, client_secret: str, redirect_uri: str
    ) -> str:
        """The Google consent URL to redirect the user to."""
        ...

    def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> str:
        """Exchange the auth code for the authorized-user token JSON (incl. refresh)."""
        ...
