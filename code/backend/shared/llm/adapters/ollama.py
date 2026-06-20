"""Ollama adapter (FR-14 / ADR-001).

Implements the :class:`~shared.llm.port.LLMProvider` port against a local Ollama
server's ``/api/generate`` endpoint. No API key is required — Ollama runs
locally. Returns raw text; higher layers own parsing/validation/retry.

A caller may pass an ``httpx.AsyncClient``; when none is given the adapter
creates one per call and closes it afterwards.
"""

from typing import Any

import httpx

from shared.errors import ProviderError


class OllamaProvider:
    """LLM provider backed by a local Ollama server."""

    def __init__(
        self,
        base_url: str,
        model: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 300.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._client = client
        # Local CPU inference of a several-billion-parameter model can take well
        # over a minute, so default to a generous timeout (httpx's 5s default
        # would abort almost every real call).
        self._timeout = timeout

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str:
        url = f"{self._base_url}/api/generate"
        payload: dict[str, Any] = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            # Every call in this app expects JSON back (extraction, research,
            # drafting, classification). Ollama's JSON mode constrains the model
            # to emit syntactically valid JSON, which small local models otherwise
            # struggle with — this is what makes a 1.5B model usable here.
            "format": "json",
            "options": {"temperature": temperature},
        }
        if system is not None:
            payload["system"] = system

        client = self._client or httpx.AsyncClient(timeout=self._timeout)
        try:
            response = await client.post(url, json=payload)
            if response.status_code // 100 != 2:
                raise ProviderError(
                    f"Ollama request failed with status {response.status_code}"
                )
            data = response.json()
            return str(data["response"])
        finally:
            if self._client is None:
                await client.aclose()
