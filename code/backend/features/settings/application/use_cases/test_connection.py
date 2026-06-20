"""TestConnection use case (SET-1).

Probes the CURRENTLY-resolved provider with a tiny prompt and reports a
structured :class:`ConnectionResult` instead of raising — the UI needs
``{ok, provider, model, error}`` to render a red/green status. A working provider
(e.g. the fake) returns ``ok=True``; any exception from ``generate`` (bad key,
unreachable Ollama host, provider 4xx/5xx) is caught and reported as
``ok=False`` with the error text. The exception is NEVER propagated.

``resolve_llm_provider`` is imported at module level so it can be monkeypatched
in unit tests; the resolved provider's ``provider`` / ``model`` labels come from
the stored settings (or env defaults) via ``GetSettings``.
"""

from features.settings.application.ports.outbound import SettingsRepository
from features.settings.application.resolve import resolve_llm_provider
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.domain.models import ConnectionResult

# A trivial, cheap probe — the response content is irrelevant, only that the
# provider answered without raising.
_PROBE_PROMPT = "Reply with the single word: OK"
_PROBE_MAX_TOKENS = 5


class TestConnection:
    """Probe the active provider and report a structured result (SET-1)."""

    # Not a pytest test class despite the ``Test`` prefix (the SET-1 use-case is
    # named TestConnection); opt out of pytest collection.
    __test__ = False

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def execute(self) -> ConnectionResult:
        # Labels reflect what will actually be used (stored row or env default).
        effective = await GetSettings(self._settings).execute()
        provider_name = effective.provider
        model_name = effective.model

        try:
            provider = await resolve_llm_provider(self._settings)
            await provider.generate(_PROBE_PROMPT, max_tokens=_PROBE_MAX_TOKENS)
        except Exception as exc:  # noqa: BLE001 - report, never propagate
            return ConnectionResult(
                ok=False,
                provider=provider_name,
                model=model_name,
                error=str(exc),
            )
        return ConnectionResult(
            ok=True, provider=provider_name, model=model_name, error=None
        )
