"""Domain models for the settings feature (SET-1).

PURE domain layer (ADR-003 hexagonal boundary): frozen dataclasses with **no**
SQLAlchemy, FastAPI, or Pydantic imports.

``LLMSettings`` is the single runtime LLM configuration. ``id`` / ``updated_at``
are assigned by PostgreSQL: a caller constructs an instance *without* them; the
repository persists it and returns a **new** frozen instance with those fields
populated (mutate via :func:`dataclasses.replace`). API keys are part of the
domain object (the resolver and Test-connection need them) but are NEVER exposed
over HTTP — the inbound adapter maps them to ``*_key_set`` booleans only.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

# A per-action override is sparse: it carries only the keys it sets
# (``provider`` / ``model`` / ``prompt``); unset keys inherit the global default.
# ``ActionConfig`` maps a canonical action id (ADR-015) to its sparse override.
ActionOverride = dict[str, str]
ActionConfig = dict[str, ActionOverride]

# Domain defaults mirror the env defaults in ``app.settings.Settings`` and the
# server defaults on the ``app_settings`` table, so a freshly-created row and an
# env fallback agree.
DEFAULT_PROVIDER = "fake"
DEFAULT_MODEL = "claude-sonnet-4"
DEFAULT_OLLAMA_BASE_URL = "http://host.docker.internal:11434"
# gpu (default, recommended) | cpu — which device the bundled Ollama engine runs
# on. "gpu" reserves the host NVIDIA card; "cpu" starts it with no device request.
DEFAULT_OLLAMA_DEVICE = "gpu"


@dataclass(frozen=True, slots=True)
class LLMSettings:
    """Runtime LLM provider configuration (SET-1), 1:1 with the ``app_settings`` row."""

    provider: str = DEFAULT_PROVIDER
    model: str = DEFAULT_MODEL
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL
    # SET-2: the bundled-engine compute device ("gpu" default | "cpu"). Read by
    # StartOllama to boot the container on the chosen device; never a secret.
    ollama_device: str = DEFAULT_OLLAMA_DEVICE
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    # FR-02 Gmail OAuth (read-only): the OAuth client + authorized-user token JSON.
    # All None until the user connects Gmail; ``gmail_token`` present == connected.
    gmail_client_id: str | None = None
    gmail_client_secret: str | None = None
    gmail_token: str | None = None
    # FR-02 incremental sync resume point (ADR-014): epoch-seconds internalDate of
    # the newest ingested message. None == never synced (show the backfill prompt).
    gmail_poll_cursor: str | None = None
    # FR-14 / ADR-015: per-AI-action overrides, a SPARSE map
    # ``action_id -> {provider?, model?, prompt?}``. An empty map reproduces the
    # single global-provider behaviour exactly; each present key overrides the global
    # ``provider`` / ``model`` (or supplies a prompt template) for just that action.
    action_config: ActionConfig = field(default_factory=dict)
    # Server-assigned on persist.
    id: UUID | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CatalogModel:
    """A downloadable Ollama library model (curated catalog, SET-2)."""

    name: str
    description: str
    sizes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ConnectionResult:
    """Outcome of a Test-connection probe (SET-1).

    ``ok`` is True when the resolved provider answered the probe prompt without
    raising; otherwise ``error`` carries the failure text. ``provider`` / ``model``
    echo what was actually used, so the UI can label the result.
    """

    ok: bool
    provider: str
    model: str
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ModelListResult:
    """Available models for a provider (SET-2), used to populate the UI dropdown.

    ``ok`` is True when the provider's model catalog was read without raising
    (Ollama ``/api/tags``, Anthropic / Gemini model APIs); otherwise ``error``
    carries the failure text (unreachable host, missing key, provider 4xx/5xx).
    ``models`` is a tuple so the result stays frozen/immutable; the inbound
    adapter maps it to a JSON list.
    """

    ok: bool
    provider: str
    models: tuple[str, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PullResult:
    """Outcome of an Ollama model download (SET-2 / ``/api/pull``).

    ``ok`` is True when the pull completed; otherwise ``error`` carries the
    failure text. ``model`` echoes the requested tag so the UI can label it.
    """

    ok: bool
    model: str
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ClearKeyResult:
    """Outcome of clearing a stored cloud API key (FR-18 / FR-14).

    ``ok`` is True whenever the request was handled cleanly — including the
    no-op cases (a provider with no key, e.g. ``ollama``, or a key that was
    already unset); clearing is idempotent and never an error. ``provider``
    echoes which provider's key was targeted; ``cleared`` is True only when a
    stored key was actually removed (False for a no-op), so the UI can phrase
    the confirmation. This NEVER carries the key value.
    """

    ok: bool
    provider: str
    cleared: bool = False
    error: str | None = None


@dataclass(frozen=True, slots=True)
class RemoveResult:
    """Outcome of an Ollama model removal (FR-18 / FR-16 / ``/api/delete``).

    The mirror of :class:`PullResult`: ``ok`` is True when the model was deleted;
    otherwise ``error`` carries the failure text (unknown tag, unreachable host).
    ``model`` echoes the requested tag so the UI can label it.
    """

    ok: bool
    model: str
    error: str | None = None


@dataclass(frozen=True, slots=True)
class StartResult:
    """Outcome of the "Start Ollama" action (SET-2).

    ``ok`` is True when the bundled Ollama container was started; ``base_url`` is
    then the in-network URL the app should use to reach it (so the UI can set the
    Ollama base URL automatically). On failure ``error`` carries the reason
    (Docker unreachable, image pull failed).
    """

    ok: bool
    base_url: str | None = None
    error: str | None = None
