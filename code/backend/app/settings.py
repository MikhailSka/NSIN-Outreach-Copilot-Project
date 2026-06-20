from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.db.enums import ActionEventType

# FR-13 per-action before/after baselines (minutes). Time-saved is the Σ over the
# value-bearing ``action_event`` rows in range of each action's ``(manual − assisted)``
# delta — so it tracks the work the COPILOT genuinely did FOR you (ADR-016).
#
# HONEST ACCOUNTING (deliberate): only the AI work you would otherwise do BY HAND is
# credited — researching the company, drafting a tailored reply, and a small
# "structuralization" for extraction. The app-mechanics that exist ONLY because of the app —
# importing a message, triaging it, capturing/annotating it by hand — are NOT a time saving
# and are credited at ZERO. Crediting them (the old defaults did: 5 min PER imported message,
# 3 min per triage) inflated the figure with work the app itself created, not work it saved.
# Each pair is env-overridable (see ``Settings`` below); the map is surfaced on the analytics
# response so the before/after claim stays transparent.
DEFAULT_ACTION_BASELINES: dict[ActionEventType, tuple[int, int]] = {
    # action_type: (manual_minutes, assisted_minutes) — the REAL savings the copilot earns
    ActionEventType.research: (20, 2),  # the AI researches the company + role for you
    ActionEventType.draft: (15, 2),  # a tailored reply grounded in your CV + the brief
    ActionEventType.extract: (1, 0),  # structuring the role fields out of the email (~1 min)
    ActionEventType.ai_edit: (5, 1),  # an instruction-driven edit you'd otherwise do by hand
    # App-mechanics — NOT a time saving (they exist only because of the app). Credited at 0.
    ActionEventType.filter: (0, 0),  # triaging an imported message is app-induced, not saved
    ActionEventType.import_: (0, 0),  # importing a message is not work the app saved you
    ActionEventType.message_added: (0, 0),  # a manual capture is your own work, not the AI's
    ActionEventType.note_added: (0, 0),  # a manual note is your own work, not the AI's
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM provider (FR-14 / ADR-001 / ADR-012). "fake" keeps a bare boot and the
    # whole test suite free of any live model or API key. The real providers are
    # local `ollama` and free-tier `gemini` (both €0).
    llm_provider: str = "fake"
    llm_model: str = "claude-sonnet-4"
    llm_api_key_ref: str = "GEMINI_API_KEY"
    ollama_base_url: str = "http://localhost:11434"

    # Persistence (ADR-005)
    database_url: str = "postgresql+asyncpg://outreach:outreach@db:5432/outreach"

    # Gmail intake (FR-02 / ADR-007 / ADR-013). The OAuth client is configured ONCE
    # here (from a Google Cloud "Web application" client); the UI is then a pure
    # "Connect Gmail" button. The per-user token is obtained via consent and stored
    # on the settings row — never here.
    gmail_oauth_client_id: str | None = None
    gmail_oauth_client_secret: str | None = None
    # OAuth callback the browser is redirected back to after Google consent. Must
    # be registered as an authorized redirect URI on the OAuth client and be
    # reachable from the browser (the API is published on :8000).
    gmail_oauth_redirect_uri: str = "http://localhost:8000/settings/gmail/callback"
    gmail_poll_interval_seconds: int = 300
    # Legacy / unused — Gmail is connected from the UI now (ADR-013), not files.
    gmail_credentials_path: str | None = None
    gmail_token_path: str | None = None

    # Analytics baselines (FR-13). The legacy single pair is retained for back-compat
    # (it is the documented headline before/after), but the per-action weighted sum
    # (ADR-016) uses ``action_baselines`` below — one (manual, assisted) pair per action.
    manual_minutes: int = 90
    assisted_minutes: int = 5

    # Per-action before/after baselines (FR-13 / ADR-016). A JSON object of
    # ``{action_id: [manual_minutes, assisted_minutes]}`` overriding the documented
    # defaults; any action absent here keeps its ``DEFAULT_ACTION_BASELINES`` pair, so a
    # partial override is fine. Env: ``ACTION_BASELINES='{"draft": [50, 4]}'``.
    action_baselines: dict[str, list[int]] = Field(default_factory=dict)

    # CORS origin for the local Next.js dashboard
    web_origin: str = "http://localhost:3000"

    def resolved_action_baselines(self) -> dict[ActionEventType, tuple[int, int]]:
        """The active per-action ``(manual, assisted)`` map (defaults + env overrides).

        Starts from :data:`DEFAULT_ACTION_BASELINES` and applies any ``action_baselines``
        override whose key is a known :class:`ActionEventType`. An unknown key is ignored
        (the catalogue is closed for v1, ADR-015/016); a malformed value (not a 2-int
        pair) falls back to the default for that action so a typo never crashes analytics.
        """
        resolved = dict(DEFAULT_ACTION_BASELINES)
        for key, pair in self.action_baselines.items():
            try:
                action = ActionEventType(key)
            except ValueError:
                continue  # unknown action id — ignore (closed catalogue)
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                resolved[action] = (int(pair[0]), int(pair[1]))
        return resolved


@lru_cache
def get_settings() -> Settings:
    return Settings()
