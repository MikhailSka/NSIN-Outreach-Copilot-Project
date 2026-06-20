"""A small process-wide async rate limiter for outbound LLM calls (FR-14).

Free-tier providers (e.g. Gemini) cap **requests per minute** per project. Rather
than only reacting to ``429``s after the fact, this limiter **paces** outbound calls
so we stay under the cap in the first place: each :meth:`acquire` reserves the next
time slot (a leaky bucket), and concurrent callers queue fairly behind it.

It is provider-agnostic and holds no state beyond the next-allowed timestamp, so a
single module-level instance throttles every call in the process (the app runs one
uvicorn worker). ``rpm <= 0`` disables it (no pacing).
"""

from __future__ import annotations

import asyncio
import time


class AsyncRateLimiter:
    """Paces calls to at most ``rpm`` per minute, process-wide and FIFO-fair."""

    def __init__(self, rpm: int) -> None:
        # Minimum seconds between consecutive calls; 0 disables pacing.
        self._interval = 60.0 / rpm if rpm > 0 else 0.0
        self._lock = asyncio.Lock()
        self._next_allowed = 0.0  # monotonic time the next call may start

    @property
    def rpm(self) -> int:
        return round(60.0 / self._interval) if self._interval > 0 else 0

    async def acquire(self) -> None:
        """Block until this call is allowed to proceed under the RPM budget."""
        if self._interval <= 0:
            return
        async with self._lock:
            now = time.monotonic()
            start = max(now, self._next_allowed)
            # Reserve this slot before releasing the lock so queued callers chain.
            self._next_allowed = start + self._interval
            wait = start - now
        if wait > 0:
            await asyncio.sleep(wait)
