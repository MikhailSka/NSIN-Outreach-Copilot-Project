"""Pydantic v2 request/response models for the SET-1 / FR-14 runtime LLM settings API.

HTTP boundary DTOs — they never leak into the domain or application layers.

The SECURITY contract lives here: ``SettingsResponse`` exposes only
``anthropic_key_set`` / ``gemini_key_set`` booleans, NEVER the raw keys. For the
per-action overrides (FR-14) the response exposes each action's ``provider`` / ``model``
and a ``prompt_set`` boolean — but NEVER the prompt template text (it can embed pasted
context) and never any secret. ``SettingsUpdateRequest`` makes every field optional so a
client sends only what it wants to change; an omitted/blank key on update leaves the
stored key untouched (enforced by the ``UpdateSettings`` use-case).
"""

from pydantic import BaseModel


class ActionOverrideResponse(BaseModel):
    """Masked view of ONE action's per-action override (FR-14 / ADR-015).

    Reports the action's effective override provider/model (``None`` when it inherits
    the global default) and whether a prompt-override template is configured. The prompt
    text itself is deliberately NOT returned.
    """

    provider: str | None = None
    model: str | None = None
    prompt_set: bool = False


class SettingsResponse(BaseModel):
    """Masked view of the runtime LLM settings (SET-1 / FR-14).

    Raw API keys are deliberately absent; only whether each key is set is
    reported, so the dashboard can show a "key configured" indicator without
    ever transmitting the secret. ``llm_provider`` / ``llm_model`` are the GLOBAL
    default; ``action_config`` carries the per-action overrides (provider/model +
    a prompt-set flag) keyed by the canonical action ids — never the prompt text.
    """

    llm_provider: str
    llm_model: str
    ollama_base_url: str
    # SET-2: which device the bundled Ollama engine boots on ("gpu" default | "cpu").
    ollama_device: str = "gpu"
    anthropic_key_set: bool = False
    gemini_key_set: bool = False
    # FR-14: per-action overrides keyed by ADR-015 action id (only actions that set one
    # appear). Provider/model + prompt_set only — never the prompt text or any secret.
    action_config: dict[str, ActionOverrideResponse] = {}
    # FR-02: whether the OAuth client is stored and whether Gmail is connected
    # (a token is held). Never the secrets themselves.
    gmail_client_set: bool = False
    gmail_connected: bool = False
    # FR-02 / ADR-014: whether at least one sync has run (a poll cursor is set), so
    # the dashboard shows the backfill prompt (false) vs the Sync button (true).
    gmail_backfilled: bool = False


class ActionOverrideUpdate(BaseModel):
    """``PUT /settings`` per-action override body — all keys optional (FR-14).

    A sparse override for one action: only the keys present are applied; a blank value
    for a key CLEARS just that key, and an emptied override reverts the action to the
    global default (enforced by ``UpdateSettings``). ``prompt`` is the override template.
    """

    provider: str | None = None
    model: str | None = None
    prompt: str | None = None


class SettingsUpdateRequest(BaseModel):
    """``PUT /settings`` body — all fields optional (partial update).

    Only the keys explicitly present are applied; a blank/missing API key leaves
    the stored key untouched (never wiped). ``action_config`` is the sparse per-action
    override map (FR-14): only the actions named are touched, and within each only the
    keys present; omit it entirely to leave per-action config unchanged.
    """

    llm_provider: str | None = None
    llm_model: str | None = None
    ollama_base_url: str | None = None
    # SET-2: the bundled-engine compute device ("gpu" | "cpu"); omitted leaves it as-is.
    ollama_device: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    action_config: dict[str, ActionOverrideUpdate] | None = None


class ConnectionTestResponse(BaseModel):
    """``POST /settings/test`` result — red/green status for the dashboard."""

    ok: bool
    provider: str
    model: str
    error: str | None = None


class ClearKeyRequest(BaseModel):
    """``POST /settings/clear-key`` body — which provider's stored key to clear.

    ``provider`` is ``gemini`` (or ``anthropic``) for a real key; ``ollama`` is a
    keyless no-op. Distinct from Gmail disconnect (a separate token, FR-02).
    """

    provider: str


class ClearKeyResponse(BaseModel):
    """``POST /settings/clear-key`` result (FR-18).

    NEVER carries the key value. ``cleared`` is True only when a stored key was
    actually removed (False for an idempotent no-op — keyless provider or a key
    that was already unset). ``ok=False`` only for an unknown provider.
    """

    ok: bool
    provider: str
    cleared: bool = False
    error: str | None = None


class ModelListResponse(BaseModel):
    """``GET /settings/models`` result — the dropdown source for a provider.

    ``models`` is the list of selectable model ids (Ollama tags, Anthropic /
    Gemini model ids). ``ok=False`` with an ``error`` means the catalog could not
    be read (unreachable Ollama, missing/invalid key) — the UI shows the message
    and falls back to a free-text model entry.
    """

    ok: bool
    provider: str
    models: list[str] = []
    error: str | None = None


class ProviderModelsEntry(BaseModel):
    """One connectable provider's selectable models (``GET /settings/models/available``)."""

    provider: str
    ok: bool
    models: list[str] = []
    error: str | None = None


class AvailableModelsResponse(BaseModel):
    """Every connectable provider's models for the per-action dropdown (FR-14).

    One entry per generation provider (Ollama, Gemini). ``ok=False`` with an ``error``
    means that provider is not usable right now (unreachable Ollama, no Gemini key) — the
    UI lists the usable ones and can surface the error for the rest, with a free-text
    fallback.
    """

    providers: list[ProviderModelsEntry] = []


class OllamaCatalogEntry(BaseModel):
    """One curated downloadable Ollama library model (``GET /settings/ollama/catalog``).

    ``sizes`` are the tags pullable as ``<name>:<size>``; an empty list means the
    model has no size variants (pull the bare ``name``).
    """

    name: str
    description: str
    sizes: list[str] = []


class OllamaCatalogResponse(BaseModel):
    """``GET /settings/ollama/catalog`` result — the curated browse list (SET-2).

    ``models`` is the popularity-ordered catalog (optionally filtered by a query).
    The lookup is a static in-memory catalog, so ``ok`` is always True; ``error``
    is kept for shape-parity with the other settings responses.
    """

    ok: bool
    models: list[OllamaCatalogEntry] = []
    error: str | None = None


class PullModelRequest(BaseModel):
    """``POST /settings/ollama/pull`` body — the Ollama tag to download."""

    model: str


class PullModelResponse(BaseModel):
    """``POST /settings/ollama/pull`` result — was the background pull started?

    SET-2 / FR-14: the pull now runs in the background, so ``ok=True`` means the
    download was *started* (not finished). Progress is polled via
    ``GET /settings/ollama/pull/progress``; ``ok=False`` means it could not start
    (e.g. a blank model name).
    """

    ok: bool
    model: str
    error: str | None = None


class PullProgressResponse(BaseModel):
    """``GET /settings/ollama/pull/progress`` result — live pull progress (SET-2).

    A snapshot of the background download started by ``POST /settings/ollama/pull``.
    ``status`` is Ollama's latest status line; ``completed`` / ``total`` are byte
    counts for the current layer (``total`` is 0 until a sized layer is reported,
    so the UI shows an indeterminate bar). ``done`` flips True when the pull
    finishes (success or failure); ``ok`` then says which, with ``error`` carrying
    the reason on failure. An unknown/never-pulled tag comes back as
    ``status="unknown", done=False``.
    """

    model: str
    status: str
    completed: int = 0
    total: int = 0
    done: bool = False
    ok: bool = False
    error: str | None = None


class ActivePullResponse(BaseModel):
    """``GET /settings/ollama/pull/active`` result — is any pull still in flight? (SET-2).

    Lets the UI re-attach to a background download after the user navigates away and
    back. ``active`` is True when a pull is still running, with ``model`` / ``status`` /
    ``completed`` / ``total`` describing it so the page can re-arm its progress poll;
    when nothing is in flight only ``active=False`` is returned. Pure in-memory read.
    """

    active: bool
    model: str = ""
    status: str = ""
    completed: int = 0
    total: int = 0


class RemoveModelRequest(BaseModel):
    """``POST /settings/ollama/remove`` body — the installed Ollama tag to delete."""

    model: str


class RemoveModelResponse(BaseModel):
    """``POST /settings/ollama/remove`` result — did the removal succeed? (FR-18)

    Mirrors :class:`PullModelResponse`. A failure (unknown tag, engine unreachable)
    comes back as ``ok=False`` with an ``error`` — never a 500.
    """

    ok: bool
    model: str
    error: str | None = None


class ResetHistoryResponse(BaseModel):
    """``POST /settings/reset-history`` result — the fresh (zeroed) row counts (FR-18).

    Reports how many conversations, contacts, and staged import rows were deleted so
    the UI can confirm the wipe. Profile, goals, and settings (keys + Gmail token)
    are preserved; only the Gmail poll cursor is additionally cleared.
    """

    conversations: int
    contacts: int
    imported_emails: int


class StartOllamaResponse(BaseModel):
    """``POST /settings/ollama/start`` result.

    On success ``base_url`` is the in-network URL the app should use to reach the
    just-started Ollama (the UI sets the Ollama base URL to it automatically).
    """

    ok: bool
    base_url: str | None = None
    error: str | None = None
