"""HTTP router for the SET-1 runtime LLM settings API (ADR-003 inbound adapter).

Thin transport layer: it resolves use-cases from the composition root (passing
the request-scoped ``AsyncSession`` from ``get_session``) and maps the domain
``LLMSettings`` to a MASKED response DTO. Domain/boundary errors are translated
by the handlers in ``app.main`` (a ``ConfigurationError`` from a bad provider
becomes a 503) — the router stays free of HTTP status plumbing.

Endpoints:
- ``GET /settings`` → masked current settings (env defaults when no row exists).
- ``PUT /settings`` → partial update (blank key never wipes a stored key) →
  masked result.
- ``POST /settings/test`` → probe the active provider → ``{ok, provider, model,
  error}`` (never raises; the fake provider returns ``ok=true``).

The masked shape NEVER carries raw keys — only ``*_key_set`` booleans. When no
row is saved yet, the booleans reflect whether the env has the relevant key, so
the dashboard is accurate before the first save.
"""

import logging
import os
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    GmailOAuthConfig,
    get_gmail_oauth_config,
    get_gmail_oauth_flow,
    get_model_catalog,
    get_ollama_engine,
    get_pull_progress_store,
    make_clear_api_key,
    make_complete_gmail_oauth,
    make_disconnect_gmail,
    make_get_settings,
    make_list_models,
    make_remove_model,
    make_reset_history,
    make_search_ollama_catalog,
    make_settings_repository,
    make_start_gmail_auth,
    make_start_ollama,
    make_start_pull_model,
    make_test_connection,
    make_update_settings,
)
from features.settings.adapters.inbound.http.schemas import (
    ActionOverrideResponse,
    ActivePullResponse,
    AvailableModelsResponse,
    ClearKeyRequest,
    ClearKeyResponse,
    ConnectionTestResponse,
    ModelListResponse,
    OllamaCatalogEntry,
    OllamaCatalogResponse,
    ProviderModelsEntry,
    PullModelRequest,
    PullModelResponse,
    PullProgressResponse,
    RemoveModelRequest,
    RemoveModelResponse,
    ResetHistoryResponse,
    SettingsResponse,
    SettingsUpdateRequest,
    StartOllamaResponse,
)
from features.settings.application.ports.outbound import (
    GmailOAuthFlow,
    ModelCatalog,
    OllamaEngine,
)
from features.settings.application.pull_progress import PullProgressStore
from features.settings.domain.models import (
    ClearKeyResult,
    ConnectionResult,
    LLMSettings,
    ModelListResult,
    PullResult,
    RemoveResult,
    StartResult,
)
from orchestrator.reset_history import ResetCounts
from shared.db.engine import get_session
from shared.errors import ConfigurationError, ProviderError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["settings"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ModelCatalogDep = Annotated[ModelCatalog, Depends(get_model_catalog)]
OllamaEngineDep = Annotated[OllamaEngine, Depends(get_ollama_engine)]
PullProgressStoreDep = Annotated[
    PullProgressStore, Depends(get_pull_progress_store)
]
GmailOAuthFlowDep = Annotated[GmailOAuthFlow, Depends(get_gmail_oauth_flow)]
GmailOAuthConfigDep = Annotated[GmailOAuthConfig, Depends(get_gmail_oauth_config)]


def _env_gmail_client_set() -> bool:
    """Whether the Gmail OAuth client is configured in the environment."""
    from app.settings import get_settings

    s = get_settings()
    return bool(s.gmail_oauth_client_id and s.gmail_oauth_client_secret)


def _env_anthropic_key_set() -> bool:
    """Whether the env exposes an Anthropic key (used only when no row exists)."""
    from app.settings import get_settings

    s = get_settings()
    # The configured key-ref var, plus the conventional ANTHROPIC_API_KEY.
    return bool(
        os.environ.get(s.llm_api_key_ref) or os.environ.get("ANTHROPIC_API_KEY")
    )


def _env_gemini_key_set() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def _mask_action_config(
    action_config: dict[str, dict[str, str]],
) -> dict[str, ActionOverrideResponse]:
    """Map the per-action overrides to the masked DTO (FR-14).

    Exposes each action's override ``provider`` / ``model`` and whether a prompt template
    is set — but NEVER the prompt text (it may embed pasted context). Only actions that
    actually carry an override appear.
    """
    masked: dict[str, ActionOverrideResponse] = {}
    for action, entry in action_config.items():
        if not isinstance(entry, dict):
            continue
        masked[action] = ActionOverrideResponse(
            provider=entry.get("provider"),
            model=entry.get("model"),
            prompt_set=bool((entry.get("prompt") or "").strip()),
        )
    return masked


def _settings_response(
    settings: LLMSettings, *, has_row: bool
) -> SettingsResponse:
    """Map domain settings to the masked DTO.

    When a row exists the booleans come from the stored keys; when it does not
    (env defaults) they fall back to the env so the indicator stays truthful.
    """
    if has_row:
        anthropic_set = bool(settings.anthropic_api_key)
        gemini_set = bool(settings.gemini_api_key)
    else:
        anthropic_set = _env_anthropic_key_set()
        gemini_set = _env_gemini_key_set()
    return SettingsResponse(
        llm_provider=settings.provider,
        llm_model=settings.model,
        ollama_base_url=settings.ollama_base_url,
        ollama_device=settings.ollama_device,
        anthropic_key_set=anthropic_set,
        gemini_key_set=gemini_set,
        action_config=_mask_action_config(settings.action_config),
        gmail_client_set=_env_gmail_client_set(),
        gmail_connected=bool(settings.gmail_token),
        gmail_backfilled=bool(settings.gmail_poll_cursor),
    )


@router.get("/settings", response_model=SettingsResponse)
async def get_settings_endpoint(session: SessionDep) -> SettingsResponse:
    """Return the current (masked) runtime LLM settings; env defaults if unsaved."""
    repo = make_settings_repository(session)
    has_row = await repo.get() is not None
    settings = await make_get_settings(session).execute()
    return _settings_response(settings, has_row=has_row)


@router.put("/settings", response_model=SettingsResponse)
async def put_settings_endpoint(
    body: SettingsUpdateRequest,
    session: SessionDep,
) -> SettingsResponse:
    """Apply a partial update (blank key preserved) and return the masked result.

    FR-14: ``action_config`` is forwarded as a sparse map — each per-action override is
    reduced to only the keys the client actually sent (``exclude_unset``), so a key the
    request omits leaves the stored value, while a key sent blank clears just it.
    """
    action_config = (
        {
            action: override.model_dump(exclude_unset=True)
            for action, override in body.action_config.items()
        }
        if body.action_config is not None
        else None
    )
    settings = await make_update_settings(session).execute(
        provider=body.llm_provider,
        model=body.llm_model,
        ollama_base_url=body.ollama_base_url,
        ollama_device=body.ollama_device,
        anthropic_api_key=body.anthropic_api_key,
        gemini_api_key=body.gemini_api_key,
        action_config=action_config,
    )
    # An upsert always leaves a row, so key_set reflects the stored keys.
    return _settings_response(settings, has_row=True)


@router.post("/settings/test", response_model=ConnectionTestResponse)
async def test_connection_endpoint(session: SessionDep) -> ConnectionTestResponse:
    """Probe the active provider; report ``{ok, provider, model, error}``."""
    result: ConnectionResult = await make_test_connection(session).execute()
    return ConnectionTestResponse(
        ok=result.ok,
        provider=result.provider,
        model=result.model,
        error=result.error,
    )


@router.post("/settings/clear-key", response_model=ClearKeyResponse)
async def clear_key_endpoint(
    body: ClearKeyRequest,
    session: SessionDep,
) -> ClearKeyResponse:
    """Clear the stored cloud API key for a provider (FR-18).

    Nulls e.g. ``gemini_api_key`` on the settings row, leaving provider/model and
    the Gmail connection untouched (distinct from Gmail disconnect). ``GET
    /settings`` then reports the key as unset. ``ollama`` is a keyless no-op; an
    already-unset key is also a harmless no-op. Reports ``{ok, provider, cleared,
    error}`` and never echoes the key.
    """
    result: ClearKeyResult = await make_clear_api_key(session).execute(body.provider)
    return ClearKeyResponse(
        ok=result.ok,
        provider=result.provider,
        cleared=result.cleared,
        error=result.error,
    )


@router.post("/settings/reset-history", response_model=ResetHistoryResponse)
async def reset_history_endpoint(session: SessionDep) -> ResetHistoryResponse:
    """Wipe all conversations, contacts, and staged imports; clear the poll cursor (FR-18).

    Preserves the owner profile, goals, and the whole settings row (provider/model,
    stored keys, the Gmail token), so the account stays connected — only the poll
    cursor is cleared, returning the dashboard to the import-history prompt. Returns
    the (now-zeroed) counts of what was removed. Idempotent on an empty install."""
    counts: ResetCounts = await make_reset_history(session).execute()
    return ResetHistoryResponse(
        conversations=counts.conversations,
        contacts=counts.contacts,
        imported_emails=counts.imported_emails,
    )


@router.get("/settings/models", response_model=ModelListResponse)
async def list_models_endpoint(
    session: SessionDep,
    catalog: ModelCatalogDep,
    provider: str | None = None,
) -> ModelListResponse:
    """List the models available to ``provider`` (defaults to the saved one).

    Populates the UI model dropdown. Never raises — a catalog failure (unreachable
    Ollama, missing/invalid key) comes back as ``ok=False`` with an ``error``.
    """
    result: ModelListResult = await make_list_models(session, catalog).execute(
        provider
    )
    return ModelListResponse(
        ok=result.ok,
        provider=result.provider,
        models=list(result.models),
        error=result.error,
    )


# The providers that can run generation AND expose a model list — the dropdown sources
# for the per-action "run with model X" override (FR-14). ``fake`` is internal-only and
# ``anthropic`` has no generation adapter wired, so neither is offered.
_GENERATION_PROVIDERS: tuple[str, ...] = ("ollama", "gemini")


@router.get("/settings/models/available", response_model=AvailableModelsResponse)
async def available_models_endpoint(
    session: SessionDep,
    catalog: ModelCatalogDep,
) -> AvailableModelsResponse:
    """List the selectable models across every connectable provider (FR-14 dropdown).

    Aggregates ``GET /settings/models`` over the generation providers (Ollama, Gemini),
    so the per-action model dropdown shows local + key-connected models in one call.
    Never raises — each provider reports its own ``ok`` / ``error`` (unreachable Ollama,
    no Gemini key), and the UI lists only the usable ones.
    """
    list_models = make_list_models(session, catalog)
    entries: list[ProviderModelsEntry] = []
    for provider in _GENERATION_PROVIDERS:
        result: ModelListResult = await list_models.execute(provider)
        entries.append(
            ProviderModelsEntry(
                provider=result.provider,
                ok=result.ok,
                models=list(result.models),
                error=result.error,
            )
        )
    return AvailableModelsResponse(providers=entries)


@router.get("/settings/ollama/catalog", response_model=OllamaCatalogResponse)
async def ollama_catalog_endpoint(query: str | None = None) -> OllamaCatalogResponse:
    """Browse the curated catalog of downloadable Ollama models (SET-2).

    Backs the "Browse models" UI. A blank/absent ``query`` returns the whole
    popularity-ordered catalog; otherwise a case-insensitive substring match over
    each model's name/description. Pure in-memory lookup — never raises.
    """
    models = make_search_ollama_catalog().execute(query)
    return OllamaCatalogResponse(
        ok=True,
        models=[
            OllamaCatalogEntry(
                name=m.name, description=m.description, sizes=list(m.sizes)
            )
            for m in models
        ],
    )


@router.post("/settings/ollama/pull", response_model=PullModelResponse)
async def pull_ollama_model_endpoint(
    body: PullModelRequest,
    session: SessionDep,
    catalog: ModelCatalogDep,
) -> PullModelResponse:
    """Start a background download of an Ollama model (SET-2 / FR-14).

    Returns immediately: ``ok=True`` means the pull was *started* (no longer blocks
    until it finishes). The UI then polls ``GET /settings/ollama/pull/progress`` for
    live progress and the final outcome. ``ok=False`` means it could not start (a
    blank model name). Only Ollama supports a local pull.
    """
    result: PullResult = await make_start_pull_model(session, catalog).execute(
        body.model
    )
    return PullModelResponse(ok=result.ok, model=result.model, error=result.error)


@router.get("/settings/ollama/pull/progress", response_model=PullProgressResponse)
async def pull_ollama_progress_endpoint(
    store: PullProgressStoreDep,
    model: str,
) -> PullProgressResponse:
    """Report live progress of the background pull for ``model`` (SET-2 / FR-14).

    Polled by the UI after ``POST /settings/ollama/pull`` starts a download. Reads
    the process-local progress store and maps the snapshot to the DTO. An unknown
    tag (never pulled, or lost to a restart) comes back as
    ``status="unknown", done=False`` rather than an error — pure in-memory read.
    """
    progress = store.get(model)
    return PullProgressResponse(
        model=progress.model,
        status=progress.status,
        completed=progress.completed,
        total=progress.total,
        done=progress.done,
        ok=progress.ok,
        error=progress.error,
    )


@router.get("/settings/ollama/pull/active", response_model=ActivePullResponse)
async def pull_ollama_active_endpoint(
    store: PullProgressStoreDep,
) -> ActivePullResponse:
    """Report whether any background pull is still in flight (SET-2 / FR-14).

    Lets the settings UI re-attach to an in-progress download after the user
    navigates away and back: the page asks this on mount and, if a pull is running,
    re-arms its progress poll. Reads the process-local store's first not-done entry —
    ``active=False`` when nothing is in flight (or progress was lost to a restart).
    Pure in-memory read; never raises.
    """
    progress = store.active()
    if progress is None:
        return ActivePullResponse(active=False)
    return ActivePullResponse(
        active=True,
        model=progress.model,
        status=progress.status,
        completed=progress.completed,
        total=progress.total,
    )


@router.post("/settings/ollama/remove", response_model=RemoveModelResponse)
async def remove_ollama_model_endpoint(
    body: RemoveModelRequest,
    session: SessionDep,
    catalog: ModelCatalogDep,
) -> RemoveModelResponse:
    """Remove an installed Ollama model from the configured local server (FR-18).

    The mirror of ``/settings/ollama/pull``: reclaims disk and drops the tag from
    the discovery dropdown. Reports ``{ok, model, error}`` — an unknown tag or an
    unreachable engine comes back as ``ok=False`` with the reason, never a 500.
    Only Ollama has a local model to remove.
    """
    result: RemoveResult = await make_remove_model(session, catalog).execute(
        body.model
    )
    return RemoveModelResponse(ok=result.ok, model=result.model, error=result.error)


@router.post("/settings/ollama/start", response_model=StartOllamaResponse)
async def start_ollama_endpoint(
    session: SessionDep,
    engine: OllamaEngineDep,
    catalog: ModelCatalogDep,
) -> StartOllamaResponse:
    """Start the bundled Ollama engine container and wait until it answers (SET-2).

    Drives the UI's "Start Ollama" button. Boots the engine on the persisted
    GPU/CPU device (``ollama_device``). Never raises — Docker/engine failures
    come back as ``ok=False`` with an ``error``. On success ``base_url`` is the
    in-network URL the app should adopt (``http://ollama:11434``).
    """
    result: StartResult = await make_start_ollama(session, engine, catalog).execute()
    return StartOllamaResponse(
        ok=result.ok, base_url=result.base_url, error=result.error
    )


# --- FR-02: UI-driven Gmail OAuth connect (ADR-013) ------------------------


@router.get("/settings/gmail/authorize")
async def gmail_authorize_endpoint(
    flow: GmailOAuthFlowDep, config: GmailOAuthConfigDep
) -> RedirectResponse:
    """Redirect the browser to Google's consent screen (FR-02 connect, step 1).

    A full-page navigation target. With no env-configured OAuth client it bounces
    back to ``/settings?gmail=error`` instead of erroring.
    """
    try:
        url = make_start_gmail_auth(flow).execute(
            client_id=config.client_id,
            client_secret=config.client_secret,
            redirect_uri=config.redirect_uri,
        )
    except (ConfigurationError, ProviderError):
        return RedirectResponse(
            f"{config.web_origin}/settings?gmail=error", status_code=302
        )
    return RedirectResponse(url, status_code=302)


@router.get("/settings/gmail/callback")
async def gmail_callback_endpoint(
    session: SessionDep,
    flow: GmailOAuthFlowDep,
    config: GmailOAuthConfigDep,
    code: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Google's redirect back (FR-02 connect, step 2): exchange the code + store it.

    Always returns the user to the web settings page with a ``gmail=connected`` or
    ``gmail=error`` flag — a declined consent (``error``) or a failed exchange both
    land on the error flag rather than a raw 4xx.
    """
    if error or not code:
        return RedirectResponse(
            f"{config.web_origin}/settings?gmail=error", status_code=302
        )
    try:
        await make_complete_gmail_oauth(session, flow).execute(
            client_id=config.client_id,
            client_secret=config.client_secret,
            code=code,
            redirect_uri=config.redirect_uri,
        )
    except (ConfigurationError, ProviderError) as exc:
        logger.warning("Gmail OAuth callback failed: %s", exc)
        return RedirectResponse(
            f"{config.web_origin}/settings?gmail=error", status_code=302
        )
    return RedirectResponse(
        f"{config.web_origin}/settings?gmail=connected", status_code=302
    )


@router.post("/settings/gmail/disconnect", response_model=SettingsResponse)
async def gmail_disconnect_endpoint(session: SessionDep) -> SettingsResponse:
    """Clear the stored Gmail token."""
    await make_disconnect_gmail(session).execute()
    settings = await make_get_settings(session).execute()
    return _settings_response(settings, has_row=True)
