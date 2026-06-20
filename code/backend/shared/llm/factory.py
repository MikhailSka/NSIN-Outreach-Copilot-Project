"""LLM provider factory (FR-14 / ADR-001).

A single dispatch point that turns a provider name (plus model and any keys)
into a concrete :class:`~shared.llm.port.LLMProvider`. Adding a provider means
adding an adapter and one branch here — no other code changes (the open/closed
seam of ADR-001).

Two entry points share the same dispatch:

- :func:`build_provider` takes the provider name, model and keys **explicitly**.
  It is what the runtime, UI-configurable settings use (SET-1): the values come
  from the ``app_settings`` row, not the environment.
- :func:`build_llm_provider` reads everything from :class:`~app.settings.Settings`
  (env / ``.env``) and delegates to :func:`build_provider`. It is used at startup
  (fail-fast lifespan check) and as the env fallback when no settings row exists.

API-key-bearing providers fail fast with a :class:`ConfigurationError` when their
key is missing/blank, so misconfiguration is obvious rather than surfacing as a
runtime 4xx from the provider.
"""

import os

from app.settings import Settings
from shared.errors import ConfigurationError
from shared.llm.adapters.fake import FakeLLM
from shared.llm.adapters.gemini import GeminiProvider
from shared.llm.adapters.ollama import OllamaProvider
from shared.llm.port import LLMProvider

_SUPPORTED = "fake, ollama, gemini"

# Used only when a provider is built with no explicit Ollama base URL (e.g. a
# settings row that never set one); keeps the local default in one place.
_DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"


def build_provider(
    provider: str,
    model: str,
    *,
    gemini_api_key: str | None = None,
    ollama_base_url: str | None = None,
) -> LLMProvider:
    """Build an :class:`LLMProvider` from explicit values (SET-1 runtime seam).

    Dispatches on ``provider``; ``fake`` needs nothing, ``ollama`` needs only a
    base URL (defaulted when omitted), and ``gemini`` requires its key — a
    missing/blank key raises :class:`~shared.errors.ConfigurationError`. An
    unknown provider raises with a message listing the supported names.
    """
    if provider == "fake":
        return FakeLLM()
    if provider == "ollama":
        return OllamaProvider(ollama_base_url or _DEFAULT_OLLAMA_BASE_URL, model)
    if provider == "gemini":
        return GeminiProvider(_require(gemini_api_key, provider, "Gemini"), model)
    raise ConfigurationError(
        f"Unknown LLM provider '{provider}'; supported: {_SUPPORTED}"
    )


def _require(key: str | None, provider: str, label: str) -> str:
    """Return a non-blank key or raise a clear ConfigurationError."""
    if key and key.strip():
        return key
    raise ConfigurationError(
        f"Missing API key for the '{provider}' provider; set the {label} API key"
    )


def _require_api_key(settings: Settings) -> str:
    key = os.environ.get(settings.llm_api_key_ref)
    if not key:
        raise ConfigurationError(
            f"Missing API key: set the '{settings.llm_api_key_ref}' environment "
            f"variable for the '{settings.llm_provider}' provider"
        )
    return key


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Build the provider configured via the environment (FR-14).

    Reads the key (when needed) from the env var named by
    ``settings.llm_api_key_ref`` so the error message keeps naming that exact
    variable, then delegates the dispatch to :func:`build_provider`. The
    ``Settings`` object only ever holds the env's choice — secrets stay in env.
    """
    provider = settings.llm_provider
    if provider in ("fake", "ollama"):
        return build_provider(
            provider, settings.llm_model, ollama_base_url=settings.ollama_base_url
        )
    if provider == "gemini":
        return build_provider(
            provider, settings.llm_model, gemini_api_key=_require_api_key(settings)
        )
    raise ConfigurationError(
        f"Unknown LLM provider '{provider}'; supported: {_SUPPORTED}"
    )
