"""Integration tests for the runtime LLM settings API (SET-1).

Uses the ``api_client`` + ``db_session`` fixtures; every test runs inside a
rolled-back transaction. The ``api_client`` override replaces ``get_llm_provider``
wholesale, so these tests exercise the real settings router + Postgres adapter
against the test DB.

Security invariant under test: the API NEVER echoes a raw API key — only
``anthropic_key_set`` / ``gemini_key_set`` booleans — and a blank/omitted key on
PUT must not wipe a previously-stored key.

Scenarios:
- GET /settings with no row → env defaults + key_set booleans.
- PUT /settings switching provider/model/base_url → GET reflects it, no raw keys.
- PUT /settings with an api key → key_set true, key never echoed; a second PUT
  with no key keeps it set.
- POST /settings/test with provider left at fake → {ok: true}.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from httpx import AsyncClient

from tests.fakes.settings_fakes import (
    FakeGmailOAuthFlow,
    FakeModelCatalog,
    FakeOllamaEngine,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


@contextmanager
def _override_catalog(catalog: FakeModelCatalog) -> Iterator[None]:
    """Swap the SET-2 model-catalog seam for an in-memory fake (no network).

    Mirrors how the ``api_client`` fixture overrides ``get_llm_provider`` — the
    real ``HttpxModelCatalog`` would hit Ollama / Anthropic / Gemini, so the
    integration tests for the model endpoints inject a scripted fake instead.
    """
    from app.composition import get_model_catalog
    from app.main import app

    app.dependency_overrides[get_model_catalog] = lambda: catalog
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_model_catalog, None)


@contextmanager
def _override_engine(
    engine: FakeOllamaEngine, catalog: FakeModelCatalog
) -> Iterator[None]:
    """Swap the SET-2 Ollama-engine + catalog seams for fakes (no Docker/network)."""
    from app.composition import get_model_catalog, get_ollama_engine
    from app.main import app

    app.dependency_overrides[get_ollama_engine] = lambda: engine
    app.dependency_overrides[get_model_catalog] = lambda: catalog
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_ollama_engine, None)
        app.dependency_overrides.pop(get_model_catalog, None)


@contextmanager
def _override_gmail(
    flow: FakeGmailOAuthFlow, *, client_configured: bool = True
) -> Iterator[None]:
    """Swap the FR-02 Gmail OAuth flow + env-config seams for fakes (no Google).

    ``client_configured`` toggles whether a Gmail OAuth client is "set in env" — so
    a test can exercise both the connect path and the unconfigured-client redirect.
    """
    from app.composition import (
        GmailOAuthConfig,
        get_gmail_oauth_config,
        get_gmail_oauth_flow,
    )
    from app.main import app

    cfg = GmailOAuthConfig(
        client_id="test-id.apps.googleusercontent.com" if client_configured else None,
        client_secret="test-secret" if client_configured else None,
        redirect_uri="http://localhost:8000/settings/gmail/callback",
        web_origin="http://localhost:3000",
    )
    app.dependency_overrides[get_gmail_oauth_flow] = lambda: flow
    app.dependency_overrides[get_gmail_oauth_config] = lambda: cfg
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_gmail_oauth_flow, None)
        app.dependency_overrides.pop(get_gmail_oauth_config, None)


class TestGetSettingsDefaults:
    async def test_get_returns_200(self, api_client: AsyncClient) -> None:
        response = await api_client.get("/settings")
        assert response.status_code == 200

    async def test_get_exposes_provider_and_model(self, api_client: AsyncClient) -> None:
        data = (await api_client.get("/settings")).json()
        assert "llm_provider" in data
        assert "llm_model" in data

    async def test_get_exposes_key_set_booleans_not_raw_keys(
        self, api_client: AsyncClient
    ) -> None:
        data = (await api_client.get("/settings")).json()
        assert "anthropic_key_set" in data
        assert "gemini_key_set" in data
        assert "anthropic_api_key" not in data
        assert "gemini_api_key" not in data

    async def test_get_exposes_ollama_base_url(self, api_client: AsyncClient) -> None:
        data = (await api_client.get("/settings")).json()
        assert "ollama_base_url" in data

    async def test_get_exposes_ollama_device_default_gpu(
        self, api_client: AsyncClient
    ) -> None:
        # SET-2: the device defaults to GPU before any save.
        data = (await api_client.get("/settings")).json()
        assert data["ollama_device"] == "gpu"


class TestPutSettingsSwitchesProvider:
    async def test_put_returns_200(self, api_client: AsyncClient) -> None:
        response = await api_client.put(
            "/settings",
            json={
                "llm_provider": "ollama",
                "llm_model": "qwen2.5",
                "ollama_base_url": "http://x:11434",
            },
        )
        assert response.status_code == 200

    async def test_get_reflects_put_provider(self, api_client: AsyncClient) -> None:
        await api_client.put(
            "/settings",
            json={
                "llm_provider": "ollama",
                "llm_model": "qwen2.5",
                "ollama_base_url": "http://x:11434",
            },
        )
        data = (await api_client.get("/settings")).json()
        assert data["llm_provider"] == "ollama"
        assert data["llm_model"] == "qwen2.5"
        assert data["ollama_base_url"] == "http://x:11434"

    async def test_put_response_has_no_raw_keys(self, api_client: AsyncClient) -> None:
        data = (
            await api_client.put(
                "/settings",
                json={"llm_provider": "ollama", "llm_model": "qwen2.5"},
            )
        ).json()
        assert "anthropic_api_key" not in data
        assert "gemini_api_key" not in data

    async def test_put_device_round_trips(self, api_client: AsyncClient) -> None:
        # SET-2: switching the device to cpu persists and is reflected on GET.
        await api_client.put(
            "/settings",
            json={"llm_provider": "ollama", "ollama_device": "cpu"},
        )
        data = (await api_client.get("/settings")).json()
        assert data["ollama_device"] == "cpu"

    async def test_put_omitting_device_preserves_it(
        self, api_client: AsyncClient
    ) -> None:
        # Set cpu, then a PUT that omits the device must leave it untouched.
        await api_client.put("/settings", json={"ollama_device": "cpu"})
        await api_client.put("/settings", json={"llm_model": "qwen2.5:14b"})
        data = (await api_client.get("/settings")).json()
        assert data["ollama_device"] == "cpu"


class TestPutSettingsKeyHandling:
    async def test_put_with_anthropic_key_sets_flag_true(
        self, api_client: AsyncClient
    ) -> None:
        data = (
            await api_client.put(
                "/settings",
                json={"llm_provider": "fake", "anthropic_api_key": "sk-test"},
            )
        ).json()
        assert data["anthropic_key_set"] is True

    async def test_put_does_not_echo_the_key(self, api_client: AsyncClient) -> None:
        response = await api_client.put(
            "/settings",
            json={"llm_provider": "fake", "anthropic_api_key": "sk-secret-value"},
        )
        assert "sk-secret-value" not in response.text

    async def test_get_after_key_put_keeps_flag_true(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "fake", "anthropic_api_key": "sk-test"},
        )
        data = (await api_client.get("/settings")).json()
        assert data["anthropic_key_set"] is True

    async def test_second_put_without_key_keeps_it_set(
        self, api_client: AsyncClient
    ) -> None:
        # First PUT stores the key.
        await api_client.put(
            "/settings",
            json={"llm_provider": "fake", "anthropic_api_key": "sk-test"},
        )
        # Second PUT changes only the model, sends no key.
        await api_client.put("/settings", json={"llm_model": "claude-3-5-haiku"})
        data = (await api_client.get("/settings")).json()
        assert data["anthropic_key_set"] is True
        assert data["llm_model"] == "claude-3-5-haiku"

    async def test_gemini_key_set_independent_of_anthropic(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "fake", "gemini_api_key": "g-test"},
        )
        data = (await api_client.get("/settings")).json()
        assert data["gemini_key_set"] is True


class TestPostSettingsTest:
    async def test_test_with_fake_provider_returns_ok(
        self, api_client: AsyncClient
    ) -> None:
        # Provider left at the default fake → connection probe succeeds.
        await api_client.put("/settings", json={"llm_provider": "fake"})
        response = await api_client.post("/settings/test")
        assert response.status_code == 200
        assert response.json()["ok"] is True

    async def test_test_echoes_provider_and_model(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings", json={"llm_provider": "fake", "llm_model": "probe-model"}
        )
        data = (await api_client.post("/settings/test")).json()
        assert data["provider"] == "fake"
        assert data["model"] == "probe-model"

    async def test_test_ok_result_has_null_error(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put("/settings", json={"llm_provider": "fake"})
        data = (await api_client.post("/settings/test")).json()
        assert data["error"] is None


class TestGetModels:
    async def test_ollama_models_listed(self, api_client: AsyncClient) -> None:
        catalog = FakeModelCatalog(ollama_models=["qwen2.5:1.5b", "llama3.1:8b"])
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models?provider=ollama")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["provider"] == "ollama"
        assert "qwen2.5:1.5b" in data["models"]

    async def test_gemini_without_key_reports_not_ok(
        self, api_client: AsyncClient
    ) -> None:
        # No key saved → the endpoint reports ok=False without an API call.
        catalog = FakeModelCatalog(gemini_models=["gemini-1.5-flash"])
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models?provider=gemini")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert catalog.listed == []

    async def test_gemini_with_saved_key_lists_models(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "gemini", "gemini_api_key": "g-test"},
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-1.5-flash", "gemini-1.5-pro"])
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models?provider=gemini")
        data = response.json()
        assert data["ok"] is True
        assert "gemini-1.5-pro" in data["models"]

    async def test_model_list_never_echoes_key(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "gemini", "gemini_api_key": "g-secret-value"},
        )
        catalog = FakeModelCatalog(gemini_models=["gemini-1.5-flash"])
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models?provider=gemini")
        assert "g-secret-value" not in response.text


class TestAvailableModels:
    """``GET /settings/models/available`` — the per-action model dropdown source (FR-14)."""

    async def test_aggregates_connected_providers(self, api_client: AsyncClient) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "gemini", "gemini_api_key": "g-test"},
        )
        catalog = FakeModelCatalog(
            ollama_models=["qwen2.5:1.5b", "llama3.1:8b"],
            gemini_models=["gemini-1.5-flash"],
        )
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models/available")
        assert response.status_code == 200
        providers = {p["provider"]: p for p in response.json()["providers"]}
        assert providers["ollama"]["ok"] is True
        assert "qwen2.5:1.5b" in providers["ollama"]["models"]
        assert providers["gemini"]["ok"] is True
        assert "gemini-1.5-flash" in providers["gemini"]["models"]

    async def test_gemini_without_key_reported_not_ok(
        self, api_client: AsyncClient
    ) -> None:
        catalog = FakeModelCatalog(ollama_models=["qwen2.5:1.5b"])
        with _override_catalog(catalog):
            response = await api_client.get("/settings/models/available")
        providers = {p["provider"]: p for p in response.json()["providers"]}
        assert providers["ollama"]["ok"] is True
        assert providers["gemini"]["ok"] is False  # no key configured


async def _await_pull_task(model: str) -> None:
    """Await the background pull task for ``model`` so the assertions are stable.

    SET-2: ``POST /settings/ollama/pull`` now returns once the download *starts*,
    leaving an ``asyncio.Task`` running. The progress-store singleton keeps a
    strong ref to it; this awaits that task (if present) so the integration tests
    observe the terminal progress state deterministically rather than racing it.
    """
    from app.composition import get_pull_progress_store

    task = get_pull_progress_store()._tasks.get(model)
    if task is not None:
        await task


class TestPullOllamaModel:
    async def test_pull_starts_in_background(self, api_client: AsyncClient) -> None:
        # The pull now STARTS in the background: the POST returns ok=true (started),
        # and the streaming variant of the catalog is driven (not the blocking one).
        catalog = FakeModelCatalog()
        with _override_catalog(catalog):
            response = await api_client.post(
                "/settings/ollama/pull", json={"model": "qwen2.5:1.5b"}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["ok"] is True
            assert data["model"] == "qwen2.5:1.5b"
            # Let the background task finish before leaving the override scope.
            await _await_pull_task("qwen2.5:1.5b")
        assert catalog.streamed[0][1] == "qwen2.5:1.5b"

    async def test_progress_reports_success_when_pull_completes(
        self, api_client: AsyncClient
    ) -> None:
        catalog = FakeModelCatalog(
            pull_events=[
                {"status": "downloading", "completed": 100, "total": 100},
                {"status": "success"},
            ]
        )
        with _override_catalog(catalog):
            await api_client.post(
                "/settings/ollama/pull", json={"model": "qwen2.5:1.5b"}
            )
            await _await_pull_task("qwen2.5:1.5b")
            progress = await api_client.get(
                "/settings/ollama/pull/progress", params={"model": "qwen2.5:1.5b"}
            )
        assert progress.status_code == 200
        body = progress.json()
        assert body["done"] is True
        assert body["ok"] is True
        assert body["error"] is None

    async def test_progress_reports_failure_from_background_pull(
        self, api_client: AsyncClient
    ) -> None:
        # A start still succeeds; the failure surfaces via the progress endpoint
        # once the background stream raises (unreachable host / unknown tag).
        catalog = FakeModelCatalog(error="model not found")
        with _override_catalog(catalog):
            start = await api_client.post(
                "/settings/ollama/pull", json={"model": "nope:latest"}
            )
            assert start.json()["ok"] is True  # started
            await _await_pull_task("nope:latest")
            progress = await api_client.get(
                "/settings/ollama/pull/progress", params={"model": "nope:latest"}
            )
        body = progress.json()
        assert body["done"] is True
        assert body["ok"] is False
        assert body["error"] is not None

    async def test_progress_unknown_model_is_not_done(
        self, api_client: AsyncClient
    ) -> None:
        # A tag that was never pulled comes back as a not-done "unknown" snapshot.
        response = await api_client.get(
            "/settings/ollama/pull/progress", params={"model": "never-pulled:latest"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["done"] is False
        assert body["status"] == "unknown"


class TestRemoveOllamaModel:
    async def test_remove_returns_ok(self, api_client: AsyncClient) -> None:
        catalog = FakeModelCatalog()
        with _override_catalog(catalog):
            response = await api_client.post(
                "/settings/ollama/remove", json={"model": "qwen2.5:1.5b"}
            )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["model"] == "qwen2.5:1.5b"
        # The endpoint forwarded the tag to the catalog adapter.
        assert catalog.removed[0][1] == "qwen2.5:1.5b"

    async def test_remove_failure_reported_not_ok(
        self, api_client: AsyncClient
    ) -> None:
        # Unknown tag / unreachable engine surfaces as ok=False, never a 500.
        catalog = FakeModelCatalog(error="Ollama model not found: nope:latest")
        with _override_catalog(catalog):
            response = await api_client.post(
                "/settings/ollama/remove", json={"model": "nope:latest"}
            )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert data["error"] is not None


class TestClearKey:
    async def test_clear_gemini_key_reports_unset_in_get_settings(
        self, api_client: AsyncClient
    ) -> None:
        # Store a Gemini key, then clear it; GET /settings must report it unset.
        await api_client.put(
            "/settings",
            json={"llm_provider": "gemini", "gemini_api_key": "g-secret"},
        )
        assert (await api_client.get("/settings")).json()["gemini_key_set"] is True

        res = await api_client.post("/settings/clear-key", json={"provider": "gemini"})
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["cleared"] is True

        data = (await api_client.get("/settings")).json()
        assert data["gemini_key_set"] is False

    async def test_clear_key_leaves_provider_and_model_untouched(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={
                "llm_provider": "gemini",
                "llm_model": "gemini-1.5-flash",
                "gemini_api_key": "g-secret",
            },
        )
        await api_client.post("/settings/clear-key", json={"provider": "gemini"})
        data = (await api_client.get("/settings")).json()
        assert data["llm_provider"] == "gemini"
        assert data["llm_model"] == "gemini-1.5-flash"

    async def test_clear_key_never_echoes_the_key(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"llm_provider": "gemini", "gemini_api_key": "g-secret-value"},
        )
        res = await api_client.post("/settings/clear-key", json={"provider": "gemini"})
        assert "g-secret-value" not in res.text

    async def test_clear_ollama_is_keyless_noop(
        self, api_client: AsyncClient
    ) -> None:
        res = await api_client.post("/settings/clear-key", json={"provider": "ollama"})
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["cleared"] is False

    async def test_clear_key_distinct_from_gmail_disconnect(
        self, api_client: AsyncClient
    ) -> None:
        # Connect Gmail AND store a Gemini key, then clear the key: Gmail stays connected.
        flow = FakeGmailOAuthFlow(token_json='{"token": "t", "refresh_token": "r"}')
        with _override_gmail(flow):
            await api_client.get("/settings/gmail/callback?code=auth-code")
        await api_client.put("/settings", json={"gemini_api_key": "g-secret"})

        await api_client.post("/settings/clear-key", json={"provider": "gemini"})
        data = (await api_client.get("/settings")).json()
        assert data["gemini_key_set"] is False
        # The Gmail token is a separate credential — clearing the LLM key never touches it.
        assert data["gmail_connected"] is True


class TestStartOllama:
    async def test_start_returns_ok_with_base_url(
        self, api_client: AsyncClient
    ) -> None:
        engine = FakeOllamaEngine(base_url="http://ollama:11434")
        catalog = FakeModelCatalog(ollama_models=[])
        with _override_engine(engine, catalog):
            response = await api_client.post("/settings/ollama/start")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["base_url"] == "http://ollama:11434"
        assert engine.started == 1

    async def test_start_failure_reported_not_ok(
        self, api_client: AsyncClient
    ) -> None:
        engine = FakeOllamaEngine(error="Could not reach Docker")
        catalog = FakeModelCatalog()
        with _override_engine(engine, catalog):
            response = await api_client.post("/settings/ollama/start")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert data["error"] is not None

    async def test_start_uses_persisted_gpu_device(
        self, api_client: AsyncClient
    ) -> None:
        # SET-2: with the device saved as gpu, the engine is started on the GPU.
        await api_client.put("/settings", json={"ollama_device": "gpu"})
        engine = FakeOllamaEngine(base_url="http://ollama:11434")
        catalog = FakeModelCatalog(ollama_models=[])
        with _override_engine(engine, catalog):
            await api_client.post("/settings/ollama/start")
        assert engine.started_with_gpu is True

    async def test_start_uses_persisted_cpu_device(
        self, api_client: AsyncClient
    ) -> None:
        # SET-2: with the device saved as cpu, the engine is started without the GPU.
        await api_client.put("/settings", json={"ollama_device": "cpu"})
        engine = FakeOllamaEngine(base_url="http://ollama:11434")
        catalog = FakeModelCatalog(ollama_models=[])
        with _override_engine(engine, catalog):
            await api_client.post("/settings/ollama/start")
        assert engine.started_with_gpu is False


class TestPerActionConfig:
    """FR-14: per-action provider/model/prompt overrides round-trip via the API.

    The masked response exposes each action's provider/model + a ``prompt_set`` flag —
    never the prompt text, never a key. Clearing reverts an action to the global default.
    """

    async def test_put_per_action_model_reflected_in_get(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={"action_config": {"draft": {"model": "qwen2.5:14b"}}},
        )
        data = (await api_client.get("/settings")).json()
        assert data["action_config"]["draft"]["model"] == "qwen2.5:14b"
        # Provider not set for the action → inherits the global default (null here).
        assert data["action_config"]["draft"]["provider"] is None
        assert data["action_config"]["draft"]["prompt_set"] is False

    async def test_put_full_provider_and_model_override(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={
                "action_config": {
                    "research": {"provider": "gemini", "model": "gemini-1.5-pro"}
                }
            },
        )
        data = (await api_client.get("/settings")).json()
        assert data["action_config"]["research"]["provider"] == "gemini"
        assert data["action_config"]["research"]["model"] == "gemini-1.5-pro"

    async def test_prompt_override_sets_flag_but_text_never_echoed(
        self, api_client: AsyncClient
    ) -> None:
        secret_prompt = "PROMPT-OVERRIDE-SENTINEL classify {message}"
        put = await api_client.put(
            "/settings",
            json={"action_config": {"filter": {"prompt": secret_prompt}}},
        )
        # The prompt text must NOT be echoed in the PUT response …
        assert secret_prompt not in put.text
        get = await api_client.get("/settings")
        # … nor in GET; only the prompt_set flag is exposed.
        assert secret_prompt not in get.text
        assert get.json()["action_config"]["filter"]["prompt_set"] is True

    async def test_per_action_response_never_carries_keys(
        self, api_client: AsyncClient
    ) -> None:
        await api_client.put(
            "/settings",
            json={
                "gemini_api_key": "g-secret-value",
                "action_config": {"draft": {"provider": "gemini", "model": "x"}},
            },
        )
        res = await api_client.get("/settings")
        assert "g-secret-value" not in res.text
        assert "gemini_api_key" not in res.text

    async def test_clearing_override_reverts_to_default(
        self, api_client: AsyncClient
    ) -> None:
        # Set, confirm, then clear by emptying the only key → entry disappears.
        await api_client.put(
            "/settings",
            json={"action_config": {"draft": {"model": "qwen2.5:14b"}}},
        )
        assert "draft" in (await api_client.get("/settings")).json()["action_config"]

        await api_client.put(
            "/settings",
            json={"action_config": {"draft": {"model": ""}}},
        )
        data = (await api_client.get("/settings")).json()
        assert "draft" not in data["action_config"]

    async def test_empty_action_config_by_default(
        self, api_client: AsyncClient
    ) -> None:
        # A fresh settings row exposes no per-action overrides (today's behaviour).
        await api_client.put("/settings", json={"llm_provider": "fake"})
        data = (await api_client.get("/settings")).json()
        assert data["action_config"] == {}


class TestGmailConnect:
    async def test_get_settings_exposes_gmail_flags(
        self, api_client: AsyncClient
    ) -> None:
        data = (await api_client.get("/settings")).json()
        assert "gmail_connected" in data
        assert "gmail_client_set" in data

    async def test_authorize_redirects_to_consent(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow(auth_url="https://consent.example/auth?x=1")
        with _override_gmail(flow):
            res = await api_client.get("/settings/gmail/authorize")
        assert res.status_code == 302
        assert res.headers["location"] == "https://consent.example/auth?x=1"

    async def test_authorize_without_client_redirects_to_error(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow()
        with _override_gmail(flow, client_configured=False):
            res = await api_client.get("/settings/gmail/authorize")
        assert res.status_code == 302
        assert "gmail=error" in res.headers["location"]

    async def test_callback_stores_token_and_connects(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow(token_json='{"token": "t", "refresh_token": "r"}')
        with _override_gmail(flow):
            res = await api_client.get("/settings/gmail/callback?code=auth-code")
        assert res.status_code == 302
        assert "gmail=connected" in res.headers["location"]
        data = (await api_client.get("/settings")).json()
        assert data["gmail_connected"] is True

    async def test_callback_error_param_redirects_to_error(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow()
        with _override_gmail(flow):
            res = await api_client.get(
                "/settings/gmail/callback?error=access_denied"
            )
        assert res.status_code == 302
        assert "gmail=error" in res.headers["location"]

    async def test_disconnect_clears_connection(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow()
        with _override_gmail(flow):
            await api_client.get("/settings/gmail/callback?code=auth-code")
        res = await api_client.post("/settings/gmail/disconnect")
        assert res.json()["gmail_connected"] is False

    async def test_token_never_echoed_over_http(
        self, api_client: AsyncClient
    ) -> None:
        flow = FakeGmailOAuthFlow(token_json='{"token": "super-secret-token"}')
        with _override_gmail(flow):
            await api_client.get("/settings/gmail/callback?code=auth-code")
        res = await api_client.get("/settings")
        assert "super-secret-token" not in res.text
