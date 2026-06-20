"""In-memory mail adapter for the whole test suite (no network, no Gmail).

``FakeMail`` implements :class:`~shared.mail.port.MailPort` with a fixed list of
messages and a fixed next-cursor, so tests can drive ``PollAndCapture`` (FR-02)
deterministically. ``fail=True`` makes ``poll`` raise
:class:`~shared.errors.ProviderError`, exercising the FR-02 auth-expired surfacing
path (the failure must propagate, never be swallowed).
"""

from shared.errors import ProviderError
from shared.mail.port import RawMail, RawThread, RawThreadMessage


class FakeMail:
    """Implements ``MailPort`` for tests.

    - ``messages``: returned by every ``poll`` call (verbatim).
    - ``cursor``: the new cursor returned alongside the messages.
    - ``fail``: when ``True``, ``poll`` raises ``ProviderError`` to simulate an
      expired/invalid credential or a poll failure (FR-02 error scenario).
    - ``threads``: returned by ``fetch_page`` (ADR-014 staged import). When omitted,
      each ``messages`` entry is wrapped as a single-inbound-message thread, so import
      tests can keep passing ``messages``.
    - ``poll_calls``: the cursors received, for assertions.
    - ``limit_calls``: the limits received (ADR-014 backfill), for assertions. A
      set ``limit`` truncates the returned messages to the most-recent ``limit``.
    """

    def __init__(
        self,
        messages: list[RawMail] | None = None,
        cursor: str | None = None,
        fail: bool = False,
        threads: list[RawThread] | None = None,
    ) -> None:
        self._messages = list(messages or [])
        self._cursor = cursor
        self._fail = fail
        self._threads = list(threads) if threads is not None else None
        self.poll_calls: list[str | None] = []
        self.limit_calls: list[int | None] = []

    async def poll(
        self, cursor: str | None, limit: int | None = None
    ) -> tuple[list[RawMail], str | None]:
        self.poll_calls.append(cursor)
        self.limit_calls.append(limit)
        if self._fail:
            raise ProviderError("mail auth/poll failed")
        messages = list(self._messages)
        if limit is not None:
            messages = messages[:limit]
        return messages, self._cursor

    async def fetch_page(
        self, page_token: str | None, page_size: int
    ) -> tuple[list[RawThread], str | None]:
        """Page over the threads using an offset encoded in ``page_token``.

        ``page_token`` is ``str(offset)`` (``None`` = start). Returns up to
        ``page_size`` threads and a next token (``None`` when exhausted), so tests can
        drive the multi-page Stage-1 load loop deterministically.
        """
        if self._fail:
            raise ProviderError("mail auth/poll failed")
        items = (
            self._threads
            if self._threads is not None
            else [self._thread_of(message) for message in self._messages]
        )
        offset = int(page_token) if page_token else 0
        window = items[offset : offset + page_size]
        next_offset = offset + page_size
        next_token = str(next_offset) if next_offset < len(items) else None
        return list(window), next_token

    @staticmethod
    def _thread_of(message: RawMail) -> RawThread:
        """Wrap a single message as a one-inbound-message thread."""
        return RawThread(
            thread_id=message.external_id,
            subject=message.subject,
            from_address=message.from_address,
            received_at=message.received_at,
            preview=message.body,
            messages=[
                RawThreadMessage(
                    external_id=message.external_id,
                    direction="inbound",
                    from_address=message.from_address,
                    body=message.body,
                    sent_at=message.received_at,
                )
            ],
        )
