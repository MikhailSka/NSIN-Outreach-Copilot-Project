"""Postgres adapter for :class:`SettingsRepository` (ADR-003).

Maps the ``AppSettings`` ORM row ↔ the ``LLMSettings`` domain dataclass and is
the sole SQLAlchemy-aware layer for runtime LLM settings. The table is a
singleton (one row), so ``get`` returns the first row (or ``None``) and ``upsert``
updates that row when present, otherwise inserts a new one — mirroring the
in-memory fake.

``flush`` (not ``commit``) keeps the transaction with the caller (and the test
rollback fixture); ``refresh`` reads the server-assigned ``id`` / ``updated_at``
back so the returned domain object is fully populated.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from features.settings.domain.models import LLMSettings
from shared.db.models.app_settings import AppSettings as AppSettingsRow


class PostgresSettingsRepository:
    """Implements ``features.settings.application.ports.outbound.SettingsRepository``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: AppSettingsRow) -> LLMSettings:
        return LLMSettings(
            id=row.id,
            provider=row.llm_provider,
            model=row.llm_model,
            ollama_base_url=row.ollama_base_url,
            ollama_device=row.ollama_device,
            anthropic_api_key=row.anthropic_api_key,
            gemini_api_key=row.gemini_api_key,
            gmail_client_id=row.gmail_client_id,
            gmail_client_secret=row.gmail_client_secret,
            gmail_token=row.gmail_token,
            gmail_poll_cursor=row.gmail_poll_cursor,
            # NULL column → empty map (no overrides == today's behaviour). Copy out so
            # the frozen domain object never aliases the ORM-attached dict (FR-14).
            action_config=dict(row.llm_action_config or {}),
            updated_at=row.updated_at,
        )

    @staticmethod
    def _apply(row: AppSettingsRow, settings: LLMSettings) -> None:
        row.llm_provider = settings.provider
        row.llm_model = settings.model
        row.ollama_base_url = settings.ollama_base_url
        row.ollama_device = settings.ollama_device
        row.anthropic_api_key = settings.anthropic_api_key
        row.gemini_api_key = settings.gemini_api_key
        row.gmail_client_id = settings.gmail_client_id
        row.gmail_client_secret = settings.gmail_client_secret
        row.gmail_token = settings.gmail_token
        row.gmail_poll_cursor = settings.gmail_poll_cursor
        # Persist the empty map as NULL so an unconfigured row stays clean; a new dict
        # each time avoids SQLAlchemy missing an in-place JSONB mutation (FR-14).
        row.llm_action_config = dict(settings.action_config) or None

    async def get(self) -> LLMSettings | None:
        result = await self._session.execute(select(AppSettingsRow))
        row = result.scalars().first()
        return self._to_domain(row) if row is not None else None

    async def upsert(self, settings: LLMSettings) -> LLMSettings:
        # Singleton: update the existing row if present, else insert a new one.
        result = await self._session.execute(select(AppSettingsRow))
        row = result.scalars().first()
        if row is None:
            row = AppSettingsRow()
            self._apply(row, settings)
            self._session.add(row)
        else:
            self._apply(row, settings)
        await self._session.flush()
        await self._session.refresh(row)
        return self._to_domain(row)
