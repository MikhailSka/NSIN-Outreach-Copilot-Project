from collections.abc import Callable


class FakeLLM:
    """Deterministic in-memory LLM for the whole test suite (no live model, no cost).

    - `responses`: a queue popped one per call; lets a test script a sequence
      (e.g. invalid-JSON-then-valid to exercise the FR-05 retry path).
    - `default`: returned once the queue is empty.
    - `handler`: optional callable(prompt) -> str for prompt-dependent answers.
    - `calls`: every prompt received, for assertions.
    """

    def __init__(
        self,
        responses: list[str] | None = None,
        *,
        default: str = "FAKE_RESPONSE",
        handler: Callable[[str], str] | None = None,
    ) -> None:
        self._responses = list(responses or [])
        self._default = default
        self._handler = handler
        self.calls: list[str] = []

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str:
        self.calls.append(prompt)
        if self._handler is not None:
            return self._handler(prompt)
        if self._responses:
            return self._responses.pop(0)
        return self._default
