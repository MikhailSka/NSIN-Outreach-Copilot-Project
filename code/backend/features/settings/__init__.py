"""Settings feature (SET-1): runtime, UI-configurable LLM provider settings.

Follows the canonical hexagonal template (ADR-003): ``domain`` (a pure frozen
``LLMSettings`` dataclass), ``application`` (the ``SettingsRepository`` port, the
``GetSettings`` / ``UpdateSettings`` / ``TestConnection`` use-cases, and the
``resolve_llm_provider`` seam), and ``adapters`` (a Postgres outbound repository
over the single-row ``app_settings`` table + an HTTP inbound router).

This feature is what lets the user switch between Gemini / local Ollama at
runtime instead of only via env (FR-14 / ADR-001 / ADR-012), with a
Test-connection probe. Secrets never leave the boundary: the HTTP layer exposes only
``*_key_set`` booleans and a blank key on update never wipes a stored key.
"""
