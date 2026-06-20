"""HTTP model-catalog adapter (SET-2 / FR-14).

Implements the :class:`~features.settings.application.ports.outbound.ModelCatalog`
port against the live provider APIs so the settings UI can populate a model
dropdown per provider and download an Ollama model:

- **Ollama** — ``GET /api/tags`` (installed models) and ``POST /api/pull``
  (download a model into the running server).
- **Gemini** — ``GET /v1beta/models`` filtered to models that support
  ``generateContent``.

Mirrors the generate-time adapters' httpx idiom: a caller may inject a shared
``httpx.AsyncClient``; when none is given the adapter opens one per call and
closes it afterwards so no socket leaks. Any non-2xx (or an Ollama error body)
raises :class:`~shared.errors.ProviderError`; the use-case turns that into a
structured result.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from shared.errors import ProviderError

_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com"

# Listing is a quick metadata read; a model pull streams gigabytes and can take
# minutes, so it gets a much longer ceiling (the UI shows a spinner meanwhile).
_LIST_TIMEOUT = 30.0
_PULL_TIMEOUT = 600.0


class HttpxModelCatalog:
    """Live provider model discovery + Ollama pull over httpx (SET-2)."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def list_ollama_models(self, base_url: str) -> list[str]:
        url = f"{base_url.rstrip('/')}/api/tags"
        data = await self._get_json(url, timeout=_LIST_TIMEOUT, provider="Ollama")
        models = data.get("models", [])
        names = [
            str(m["name"])
            for m in models
            if isinstance(m, dict) and m.get("name")
        ]
        return sorted(names)

    async def pull_ollama_model(self, base_url: str, model: str) -> None:
        url = f"{base_url.rstrip('/')}/api/pull"
        # stream=False makes Ollama hold the connection until the pull finishes
        # and return a single final JSON, so one awaited request == done.
        payload = {"model": model, "stream": False}
        client = self._client or httpx.AsyncClient(timeout=_PULL_TIMEOUT)
        try:
            response = await client.post(url, json=payload)
            if response.status_code // 100 != 2:
                raise ProviderError(
                    f"Ollama pull failed with status {response.status_code}"
                )
            data = self._json(response, provider="Ollama")
            # Ollama reports a failed pull (e.g. unknown tag) as a 200 with an
            # ``error`` field rather than a 4xx, so check the body too.
            error = data.get("error")
            if error:
                raise ProviderError(f"Ollama pull failed: {error}")
        finally:
            if self._client is None:
                await client.aclose()

    async def pull_ollama_model_stream(
        self, base_url: str, model: str
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream an Ollama pull, yielding each progress event (SET-2 / FR-14).

        The streaming sibling of :meth:`pull_ollama_model`: ``stream=True`` makes
        Ollama emit a JSON line per progress tick rather than holding the
        connection until completion, so a background task can surface download
        progress to the UI. Each yielded dict is one Ollama event — a status line
        (``{"status": "...", "digest": "...", "total": <int>, "completed": <int>}``),
        a final ``{"status": "success"}``, or an error ``{"error": "..."}`` (which
        Ollama may report on a 200 body); the caller inspects ``error``.

        Unlike the metadata reads this uses NO read/total timeout (``read=None``)
        so a multi-gigabyte pull that takes many minutes never times out; only the
        connect/write/pool phases are bounded. A non-2xx status raises
        :class:`~shared.errors.ProviderError`.
        """
        url = f"{base_url.rstrip('/')}/api/pull"
        payload = {"model": model, "stream": True}
        timeout = httpx.Timeout(connect=15.0, read=None, write=30.0, pool=15.0)
        client = self._client or httpx.AsyncClient(timeout=timeout)
        try:
            async with client.stream("POST", url, json=payload) as response:
                if response.status_code // 100 != 2:
                    raise ProviderError(
                        f"Ollama pull failed with status {response.status_code}"
                    )
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError as exc:
                        raise ProviderError(
                            "Ollama returned a non-JSON pull event"
                        ) from exc
                    if isinstance(event, dict):
                        yield event
        finally:
            if self._client is None:
                await client.aclose()

    async def remove_ollama_model(self, base_url: str, model: str) -> None:
        url = f"{base_url.rstrip('/')}/api/delete"
        # httpx forbids a body on ``client.delete``; use ``request`` so the tag goes
        # in the JSON body Ollama expects. Ollama answers 200 on success and 404 when
        # the tag is not installed — both are mapped to a clear ProviderError.
        payload = {"model": model}
        client = self._client or httpx.AsyncClient(timeout=_LIST_TIMEOUT)
        try:
            response = await client.request("DELETE", url, json=payload)
            if response.status_code == 404:
                raise ProviderError(f"Ollama model not found: {model}")
            if response.status_code // 100 != 2:
                raise ProviderError(
                    f"Ollama remove failed with status {response.status_code}"
                )
        finally:
            if self._client is None:
                await client.aclose()

    async def list_gemini_models(self, api_key: str) -> list[str]:
        url = f"{_GEMINI_BASE_URL}/v1beta/models?pageSize=1000&key={api_key}"
        data = await self._get_json(url, timeout=_LIST_TIMEOUT, provider="Gemini")
        items = data.get("models", [])
        names: list[str] = []
        for m in items:
            if not isinstance(m, dict):
                continue
            methods = m.get("supportedGenerationMethods") or []
            name = m.get("name")
            if name and "generateContent" in methods:
                # The API returns "models/gemini-1.5-flash"; the generate adapter
                # wants the bare id ("gemini-1.5-flash").
                names.append(str(name).removeprefix("models/"))
        return names

    async def _get_json(
        self,
        url: str,
        *,
        timeout: float,
        provider: str,
    ) -> dict[str, Any]:
        client = self._client or httpx.AsyncClient(timeout=timeout)
        try:
            response = await client.get(url)
            if response.status_code // 100 != 2:
                raise ProviderError(
                    f"{provider} request failed with status {response.status_code}"
                )
            return self._json(response, provider=provider)
        finally:
            if self._client is None:
                await client.aclose()

    @staticmethod
    def _json(response: httpx.Response, *, provider: str) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(f"{provider} returned a non-JSON body") from exc
        if not isinstance(data, dict):
            raise ProviderError(f"{provider} returned an unexpected body")
        return data
