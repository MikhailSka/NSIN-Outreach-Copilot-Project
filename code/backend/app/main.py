import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.composition import build_llm_provider
from app.settings import get_settings
from features.ai_edit.adapters.inbound.http.router import router as ai_edit_router
from features.analytics.adapters.inbound.http.router import router as analytics_router
from features.drafting.adapters.inbound.http.router import router as drafting_router
from features.extraction.adapters.inbound.http.router import router as extraction_router
from features.fit.adapters.inbound.http.router import router as fit_router
from features.intake.adapters.inbound.http.router import router as intake_router
from features.profile.adapters.inbound.http.router import router as profile_router
from features.research.adapters.inbound.http.router import router as research_router
from features.settings.adapters.inbound.http.router import router as settings_router
from features.tracking.adapters.inbound.http.router import router as tracking_router
from orchestrator.adapters.inbound.http.router import router as pipeline_router
from shared.errors import (
    ConfigurationError,
    NotFoundError,
    ProviderError,
    ValidationError,
)

# Ensure app-level INFO logs reach stdout (uvicorn only configures its own loggers by
# default). Idempotent: a no-op once a root handler exists. The import pipeline logs
# per-stage decisions at INFO so a run is fully observable in ``docker compose logs``.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# httpx logs each request URL at INFO — which for Gemini includes the API key in the
# query string. Keep it at WARNING so a secret never lands in the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Fail fast on a misconfigured LLM provider (FR-14 / ADR-001).

    Building the provider once at startup surfaces an unknown provider name or a
    missing API key as a clear :class:`~shared.errors.ConfigurationError` before
    the first request, instead of mid-flight. The default ``fake`` provider boots
    cleanly with no env vars, so importing ``app`` in tests stays cheap.
    """
    settings = get_settings()
    build_llm_provider()  # raises ConfigurationError if misconfigured
    logger.info("LLM provider active: %s", settings.llm_provider)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Outreach Copilot API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Map domain/boundary errors to HTTP status codes (ADR-003): the adapters and
    # use-cases raise these; the transport layer stays free of status plumbing.
    @app.exception_handler(ValidationError)
    async def _on_validation_error(
        _request: Request, exc: ValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(NotFoundError)
    async def _on_not_found_error(
        _request: Request, exc: NotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConfigurationError)
    async def _on_configuration_error(
        _request: Request, exc: ConfigurationError
    ) -> JSONResponse:
        # A disabled/misconfigured optional integration (e.g. Gmail auto-capture is
        # not set up) is a clear 503 "service unavailable", not a 500 — paste intake
        # remains the always-available path (ADR-007).
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(ProviderError)
    async def _on_provider_error(
        _request: Request, exc: ProviderError
    ) -> JSONResponse:
        # An external provider failed mid-request (e.g. Gmail auth expired during a
        # poll, FR-02 #3). Surface it as a 502 so the failure is explicit, never
        # silently swallowed.
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # Feature routers are included here as they land (Inc 3+). The pipeline router
    # owns POST /messages (paste intake + the BACKGROUND extract→research→draft
    # pipeline, ADR-006 asynchronous); the intake router owns POST /intake/poll (FR-02
    # Gmail auto-capture), the one route the intake feature mounts itself.
    app.include_router(profile_router)
    app.include_router(tracking_router)
    app.include_router(pipeline_router)
    app.include_router(intake_router)
    app.include_router(extraction_router)
    app.include_router(research_router)
    app.include_router(drafting_router)
    app.include_router(fit_router)
    app.include_router(analytics_router)
    app.include_router(settings_router)
    # FR-19 / ADR-015: the ``ai_edit`` action over an existing conversation. Mounted
    # last; its routes are conversation-scoped (POST /conversations/{id}/ai-edit[/apply])
    # and never collide with the literal /conversations collection route.
    app.include_router(ai_edit_router)
    return app


app = create_app()
