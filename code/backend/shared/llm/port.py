from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """The single port every LLM call goes through (FR-14 / ADR-001).

    Adding a provider = implementing this Protocol; no other code changes.
    `generate` returns raw text. Higher layers (e.g. extraction, FR-05) own JSON
    parsing + schema validation + retry, so the port stays provider-agnostic.
    """

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str: ...
