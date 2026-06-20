"""Runtime, UI-configurable application settings (SET-1 + FR-02 Gmail OAuth).

A single-row table holding the LLM provider choice, model, Ollama base URL, the
(optional) Gemini API key, and the (optional) Gmail OAuth client + token. It lets
the user switch provider and connect Gmail at runtime from the settings page
instead of only via env. The application treats it as a singleton: the settings
repository reads the first row and upserts in place.

Secrets (API key, Gmail client secret + token) are stored as plain text
(local-first, single-user app, ADR-005); they are NEVER returned over the API —
the HTTP layer exposes only ``*_key_set`` / ``gmail_connected`` booleans.
"""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.models._types import updated_at, uuid_pk


class AppSettings(Base):
    """Single-row runtime LLM configuration (SET-1)."""

    __tablename__ = "app_settings"

    id: Mapped[uuid.UUID] = uuid_pk()
    llm_provider: Mapped[str] = mapped_column(
        sa.String(50), nullable=False, server_default="fake"
    )
    llm_model: Mapped[str] = mapped_column(
        sa.String(120), nullable=False, server_default="claude-sonnet-4"
    )
    ollama_base_url: Mapped[str] = mapped_column(
        sa.String(255),
        nullable=False,
        server_default="http://host.docker.internal:11434",
    )
    # SET-2: which device the bundled Ollama engine runs on — "gpu" (default,
    # reserve the host NVIDIA card) or "cpu" (no device request). Read by
    # StartOllama; supersedes the legacy OLLAMA_DEVICE env var.
    ollama_device: Mapped[str] = mapped_column(
        sa.String(10), nullable=False, server_default="gpu"
    )
    anthropic_api_key: Mapped[str | None] = mapped_column(sa.String(255))
    gemini_api_key: Mapped[str | None] = mapped_column(sa.String(255))
    # FR-14 / ADR-015: per-AI-action overrides — a sparse map
    # ``action_id -> {provider?, model?, prompt?}`` keyed by the canonical action ids.
    # NULL / {} reproduces today's single global-provider behaviour exactly; each set
    # key overrides the global default (``llm_provider`` / ``llm_model``) for that action.
    llm_action_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # FR-02 Gmail OAuth (read-only): the user's OAuth client + the authorized-user
    # token JSON. NULL until the user connects Gmail from the settings page.
    gmail_client_id: Mapped[str | None] = mapped_column(sa.Text())
    gmail_client_secret: Mapped[str | None] = mapped_column(sa.Text())
    gmail_token: Mapped[str | None] = mapped_column(sa.Text())
    # FR-02 incremental sync (ADR-014): epoch-seconds internalDate of the newest
    # ingested message. NULL == never synced (the dashboard shows the backfill
    # prompt); a value == synced (Sync fetches only messages after it).
    gmail_poll_cursor: Mapped[str | None] = mapped_column(sa.Text())
    updated_at: Mapped[datetime] = updated_at()
