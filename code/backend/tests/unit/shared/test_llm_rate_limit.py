"""Unit tests for LLM rate-limit control (FR-14).

Covers the proactive :class:`AsyncRateLimiter` pacing and the reactive 429 handling
in the Gemini adapter — honouring the server-reported reset delay
(``RetryInfo.retryDelay`` / ``Retry-After``) before falling back to backoff.
"""

from __future__ import annotations

import time

import httpx
import pytest

from shared.llm.adapters.gemini import (
    _MAX_BACKOFF_SECONDS,
    _retry_delay_seconds,
    _retry_info_delay,
)
from shared.llm.rate_limit import AsyncRateLimiter

pytestmark = pytest.mark.asyncio


def _resp(status: int, *, body: dict | None = None, headers: dict | None = None):
    return httpx.Response(status, json=body or {}, headers=headers or {})


def _retry_info_body(delay: str) -> dict:
    return {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.RetryInfo",
                    "retryDelay": delay,
                },
                {"@type": "type.googleapis.com/google.rpc.QuotaFailure"},
            ],
        }
    }


class TestRetryDelay:
    def test_honours_retry_info_body(self) -> None:
        resp = _resp(429, body=_retry_info_body("33s"))
        assert _retry_delay_seconds(resp, attempt=0) == pytest.approx(33.0)

    def test_parses_fractional_seconds(self) -> None:
        assert _retry_info_delay(_resp(429, body=_retry_info_body("1.5s"))) == pytest.approx(1.5)

    def test_retry_after_header_takes_precedence(self) -> None:
        resp = _resp(429, body=_retry_info_body("33s"), headers={"Retry-After": "5"})
        assert _retry_delay_seconds(resp, attempt=3) == pytest.approx(5.0)

    def test_falls_back_to_exponential_backoff(self) -> None:
        # No header, no RetryInfo → 2**attempt.
        assert _retry_delay_seconds(_resp(429, body={}), attempt=3) == pytest.approx(8.0)

    def test_caps_a_huge_reset(self) -> None:
        # A per-day quota can report a very long delay; we cap so we don't hang.
        resp = _resp(429, body=_retry_info_body("99999s"))
        assert _retry_delay_seconds(resp, attempt=0) == _MAX_BACKOFF_SECONDS


class TestAsyncRateLimiter:
    async def test_disabled_when_rpm_zero(self) -> None:
        limiter = AsyncRateLimiter(0)
        start = time.monotonic()
        await limiter.acquire()
        await limiter.acquire()
        assert time.monotonic() - start < 0.05  # no pacing

    async def test_paces_consecutive_calls(self) -> None:
        # 600 rpm → 0.1s between calls; the second acquire waits ~0.1s.
        limiter = AsyncRateLimiter(600)
        start = time.monotonic()
        await limiter.acquire()  # first slot is immediate
        await limiter.acquire()  # second waits one interval
        assert time.monotonic() - start >= 0.09

    def test_reports_rpm(self) -> None:
        assert AsyncRateLimiter(30).rpm == 30
        assert AsyncRateLimiter(0).rpm == 0
