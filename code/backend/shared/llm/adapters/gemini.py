"""Google Gemini adapter (FR-14 / ADR-001).

Implements the :class:`~shared.llm.port.LLMProvider` port against the Gemini
``generateContent`` endpoint. The API key is sent as the ``key`` query
parameter. Returns raw text; higher layers own parsing/validation.

**Rate-limit control** (free-tier RPM/TPM/RPD caps, per project): a process-wide
:class:`~shared.llm.rate_limit.AsyncRateLimiter` paces outbound calls to stay under
the per-minute budget (``GEMINI_MAX_RPM``), and a ``429`` waits the *exact* reset the
API reports (``RetryInfo.retryDelay`` / ``Retry-After``) before retrying — capped so a
per-day quota (resets at midnight Pacific) degrades to a ``ProviderError`` the caller
handles, rather than hanging.

A caller may pass an ``httpx.AsyncClient``; when none is given the adapter
creates one per call and closes it afterwards.
"""

import asyncio
import logging
import os
from typing import Any

import httpx

from shared.errors import ProviderError
from shared.llm.rate_limit import AsyncRateLimiter

logger = logging.getLogger(__name__)

# Free-tier Gemini rate-limits (HTTP 429). Two layers of defence:
# 1. PROACTIVE — pace outbound calls to stay under the per-minute request cap so we
#    rarely hit 429 at all (see the process-wide limiter below).
# 2. REACTIVE — when a 429 still happens, wait the *exact* reset the API reports
#    (``RetryInfo.retryDelay`` in the body, or a ``Retry-After`` header) before
#    retrying, instead of guessing. Waits are capped so a per-DAY quota (which only
#    resets at midnight Pacific) degrades gracefully instead of hanging for hours.
_MAX_ATTEMPTS = 5
_MAX_BACKOFF_SECONDS = 60.0

# Requests-per-minute budget for the proactive limiter. Conservative default for the
# free tier; raise via ``GEMINI_MAX_RPM`` (e.g. flash-lite allows more). 0 disables.
_GEMINI_MAX_RPM_ENV = "GEMINI_MAX_RPM"
_DEFAULT_RPM = 15

# Process-wide limiter (lazily built so the RPM env is read at first use, after the
# app has loaded its .env). The app runs one uvicorn worker, so one instance paces
# every Gemini call in the process.
_limiter: AsyncRateLimiter | None = None
_limiter_lock = asyncio.Lock()


def _read_max_rpm() -> int:
    try:
        return max(0, int(os.environ.get(_GEMINI_MAX_RPM_ENV, _DEFAULT_RPM)))
    except ValueError:
        return _DEFAULT_RPM


async def _get_limiter() -> AsyncRateLimiter:
    global _limiter
    if _limiter is None:
        async with _limiter_lock:
            if _limiter is None:
                _limiter = AsyncRateLimiter(_read_max_rpm())
    return _limiter


def _parse_duration_seconds(value: str) -> float | None:
    """Parse a protobuf duration string like ``"33s"`` / ``"1.5s"`` to seconds."""
    try:
        return float(value.strip().rstrip("s"))
    except (ValueError, AttributeError):
        return None


def _retry_delay_seconds(response: httpx.Response, attempt: int) -> float:
    """How long to wait before retrying a 429 — honour what the server tells us.

    Order of preference: the ``Retry-After`` header, then Gemini's
    ``RetryInfo.retryDelay`` in the JSON error body (the exact reset it reports),
    then exponential backoff. Always capped at :data:`_MAX_BACKOFF_SECONDS`.
    """
    header = response.headers.get("Retry-After", "")
    if header:
        try:
            return min(float(header), _MAX_BACKOFF_SECONDS)
        except ValueError:
            pass
    body_delay = _retry_info_delay(response)
    if body_delay is not None:
        return min(body_delay, _MAX_BACKOFF_SECONDS)
    return min(2.0**attempt, _MAX_BACKOFF_SECONDS)


def _retry_info_delay(response: httpx.Response) -> float | None:
    """Extract ``RetryInfo.retryDelay`` from a Gemini 429 error body, if present."""
    try:
        details = response.json().get("error", {}).get("details", [])
    except (ValueError, AttributeError, TypeError):
        return None
    for detail in details:
        if isinstance(detail, dict) and str(detail.get("@type", "")).endswith(
            "RetryInfo"
        ):
            return _parse_duration_seconds(str(detail.get("retryDelay", "")))
    return None


class GeminiProvider:
    """LLM provider backed by the Google Gemini API."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._client = client

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str:
        url = (
            f"{self._base_url}/v1beta/models/{self._model}:generateContent"
            f"?key={self._api_key}"
        )
        generation_config: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            generation_config["maxOutputTokens"] = max_tokens
        payload: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        if system is not None:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        # A generous read timeout: a long prompt (e.g. a full email thread) can take
        # several seconds, well past httpx's 5s default — which previously surfaced as
        # an unhandled ``httpx.ReadTimeout`` (a 500) mid-import.
        client = self._client or httpx.AsyncClient(timeout=httpx.Timeout(60.0))
        try:
            return await self._post_with_retry(client, url, payload)
        finally:
            if self._client is None:
                await client.aclose()

    async def _post_with_retry(
        self, client: httpx.AsyncClient, url: str, payload: dict[str, Any]
    ) -> str:
        limiter = await _get_limiter()
        for attempt in range(_MAX_ATTEMPTS):
            last = attempt == _MAX_ATTEMPTS - 1
            # Proactive pacing: stay under the per-minute request budget. Each retry
            # is also a request, so it acquires too (cheap once a slot is free).
            await limiter.acquire()
            try:
                response = await client.post(url, json=payload)
            except httpx.HTTPError as exc:
                # Transport failure (timeout, reset): retry, else surface as a
                # ProviderError so callers degrade gracefully instead of crashing.
                logger.warning("Gemini transport error (attempt %d): %s", attempt + 1, exc)
                if last:
                    raise ProviderError(f"Gemini request failed: {exc}") from exc
                await asyncio.sleep(min(2.0**attempt, _MAX_BACKOFF_SECONDS))
                continue

            if response.status_code == 429:
                wait = _retry_delay_seconds(response, attempt)
                logger.warning(
                    "Gemini rate-limited (429), attempt %d — waiting %.1fs for reset",
                    attempt + 1, wait,
                )
                if last:
                    raise ProviderError("Gemini rate limit exceeded; try again later")
                await asyncio.sleep(wait)
                continue

            if response.status_code // 100 != 2:
                logger.warning(
                    "Gemini status %d: %s", response.status_code, response.text[:300]
                )
                raise ProviderError(
                    f"Gemini request failed with status {response.status_code}"
                )

            data = response.json()
            return str(data["candidates"][0]["content"]["parts"][0]["text"])
        raise ProviderError("Gemini request failed after retries")  # unreachable
