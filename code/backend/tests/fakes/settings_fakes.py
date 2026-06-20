"""In-memory fake for the settings feature's outbound port (SET-1).

Used by unit tests. Implements ``SettingsRepository`` (the single-row runtime
LLM settings store) without I/O, mirroring the Postgres adapter's semantics:
``get`` returns the stored row (or ``None`` when nothing has been saved yet) and
``upsert`` replaces it, assigning ``id`` / ``updated_at`` on first insert.

All fakes mirror the conventions established in ``research_fakes.py``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

# The production modules below are the target of the RED phase — they may not
# exist yet, so the tests importing this fake fail with ImportError until the
# implementer creates them.
from features.settings.application.ports.outbound import (  # noqa: F401
    GmailOAuthFlow,
    ModelCatalog,
    OllamaEngine,
    SettingsRepository,
)
from features.settings.domain.models import LLMSettings
from shared.errors import ProviderError


class InMemorySettingsRepository:
    """Implements the ``SettingsRepository`` Protocol (async, single row)."""

    def __init__(self, initial: LLMSettings | None = None) -> None:
        self._row: LLMSettings | None = initial

    async def get(self) -> LLMSettings | None:
        return self._row

    async def upsert(self, settings: LLMSettings) -> LLMSettings:
        now = datetime.now(UTC)
        if settings.id is None:
            persisted = replace(settings, id=uuid4(), updated_at=now)
        else:
            persisted = replace(settings, updated_at=now)
        self._row = persisted
        return persisted


class FakeModelCatalog:
    """Implements the ``ModelCatalog`` Protocol without I/O (SET-2).

    Returns scripted model lists per provider and records pull calls so tests can
    assert what was requested. When ``error`` is set every method raises a
    ``ProviderError`` with that text, simulating an unreachable host / bad key.
    """

    def __init__(
        self,
        *,
        ollama_models: list[str] | None = None,
        gemini_models: list[str] | None = None,
        error: str | None = None,
        pull_events: list[dict[str, Any]] | None = None,
    ) -> None:
        self._ollama = list(ollama_models or [])
        self._gemini = list(gemini_models or [])
        self._error = error
        # Scripted progress events yielded by ``pull_ollama_model_stream`` (SET-2
        # background pull). Defaults to a minimal success sequence so the
        # streaming path "just works"; tests override it to script progress /
        # error events.
        self._pull_events = (
            pull_events
            if pull_events is not None
            else [
                {"status": "pulling manifest"},
                {"status": "downloading", "completed": 100, "total": 100},
                {"status": "success"},
            ]
        )
        # Call records for assertions.
        self.listed: list[str] = []
        self.pulled: list[tuple[str, str]] = []
        self.streamed: list[tuple[str, str]] = []
        self.removed: list[tuple[str, str]] = []

    def _guard(self) -> None:
        if self._error is not None:
            raise ProviderError(self._error)

    async def list_ollama_models(self, base_url: str) -> list[str]:
        self.listed.append("ollama")
        self._guard()
        return list(self._ollama)

    async def pull_ollama_model(self, base_url: str, model: str) -> None:
        self._guard()
        self.pulled.append((base_url, model))

    async def pull_ollama_model_stream(
        self, base_url: str, model: str
    ) -> AsyncIterator[dict[str, Any]]:
        self.streamed.append((base_url, model))
        self._guard()
        for event in self._pull_events:
            yield event

    async def remove_ollama_model(self, base_url: str, model: str) -> None:
        self._guard()
        self.removed.append((base_url, model))

    async def list_gemini_models(self, api_key: str) -> list[str]:
        self.listed.append("gemini")
        self._guard()
        return list(self._gemini)


class FakeOllamaEngine:
    """Implements the ``OllamaEngine`` Protocol without Docker (SET-2).

    Records how many times a start was requested, the ``use_gpu`` value of the
    last/each start (SET-2 device selection), and returns a fixed base URL. When
    ``error`` is set ``ensure_running`` raises, simulating Docker being unreachable
    or an image-pull failure.
    """

    def __init__(
        self,
        *,
        base_url: str = "http://ollama:11434",
        error: str | None = None,
    ) -> None:
        self._base_url = base_url
        self._error = error
        self.started = 0
        # The device of the most recent start (None until started), plus the full
        # history, so tests can assert the persisted device flowed through.
        self.started_with_gpu: bool | None = None
        self.gpu_calls: list[bool] = []

    async def ensure_running(self, *, use_gpu: bool) -> str:
        self.started += 1
        self.started_with_gpu = use_gpu
        self.gpu_calls.append(use_gpu)
        if self._error is not None:
            raise ProviderError(self._error)
        return self._base_url


class FakeGmailOAuthFlow:
    """Implements the ``GmailOAuthFlow`` Protocol without Google (FR-02 / ADR-013).

    Returns a scripted consent URL and token JSON, and records the exchanged codes.
    When ``error`` is set both steps raise, simulating a Google failure.
    """

    def __init__(
        self,
        *,
        auth_url: str = "https://accounts.google.com/o/oauth2/auth?fake=1",
        token_json: str = '{"token": "fake-access", "refresh_token": "fake-refresh"}',
        error: str | None = None,
    ) -> None:
        self._auth_url = auth_url
        self._token_json = token_json
        self._error = error
        self.exchanged: list[str] = []

    def authorization_url(
        self, *, client_id: str, client_secret: str, redirect_uri: str
    ) -> str:
        if self._error is not None:
            raise ProviderError(self._error)
        return self._auth_url

    def exchange_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        code: str,
    ) -> str:
        self.exchanged.append(code)
        if self._error is not None:
            raise ProviderError(self._error)
        return self._token_json
