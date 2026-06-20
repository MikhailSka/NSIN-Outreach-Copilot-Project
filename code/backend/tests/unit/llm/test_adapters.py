"""Unit tests for LLM HTTP adapters (FR-14 / ADR-001).

Covers OllamaProvider and GeminiProvider.
All HTTP is mocked with respx — no live network calls.

Test organisation:
- TestOllamaProviderGenerate       — happy path, request shape, error path
- TestGeminiProviderGenerate       — happy path, request shape, error path
"""

import httpx
import pytest
import respx

from shared.errors import ProviderError
from shared.llm.adapters.gemini import GeminiProvider
from shared.llm.adapters.ollama import OllamaProvider

# ---------------------------------------------------------------------------
# OllamaProvider
# ---------------------------------------------------------------------------

OLLAMA_URL = "http://localhost:11434/api/generate"


class TestOllamaProviderGenerate:
    @respx.mock
    async def test_returns_response_field(self) -> None:
        respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "hi there"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            result = await provider.generate("Say hi")
        assert result == "hi there"

    @respx.mock
    async def test_request_json_contains_model(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="mistral", client=client
            )
            await provider.generate("ping")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["model"] == "mistral"

    @respx.mock
    async def test_request_json_contains_prompt(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            await provider.generate("What is Hexagonal Architecture?")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["prompt"] == "What is Hexagonal Architecture?"

    @respx.mock
    async def test_request_sets_stream_false(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            await provider.generate("ping")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["stream"] is False

    @respx.mock
    async def test_request_json_contains_temperature_in_options(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            await provider.generate("ping", temperature=0.5)
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["options"]["temperature"] == pytest.approx(0.5)

    @respx.mock
    async def test_system_prompt_included_when_provided(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            await provider.generate("ping", system="Be concise.")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body.get("system") == "Be concise."

    @respx.mock
    async def test_system_prompt_omitted_when_not_provided(self) -> None:
        route = respx.post(OLLAMA_URL).mock(
            return_value=httpx.Response(200, json={"response": "ok"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            await provider.generate("ping")
        import json
        body = json.loads(route.calls[0].request.content)
        assert "system" not in body

    @respx.mock
    async def test_raises_provider_error_on_non_200(self) -> None:
        respx.post(OLLAMA_URL).mock(return_value=httpx.Response(503, json={"error": "down"}))
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            with pytest.raises(ProviderError):
                await provider.generate("ping")

    @respx.mock
    async def test_raises_provider_error_on_404(self) -> None:
        respx.post(OLLAMA_URL).mock(return_value=httpx.Response(404, json={"error": "no model"}))
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://localhost:11434", model="llama3", client=client
            )
            with pytest.raises(ProviderError):
                await provider.generate("ping")

    @respx.mock
    async def test_custom_base_url_is_used(self) -> None:
        custom_url = "http://remote-ollama:11434/api/generate"
        route = respx.post(custom_url).mock(
            return_value=httpx.Response(200, json={"response": "remote reply"})
        )
        async with httpx.AsyncClient() as client:
            provider = OllamaProvider(
                base_url="http://remote-ollama:11434", model="llama3", client=client
            )
            result = await provider.generate("ping")
        assert result == "remote reply"
        assert route.called


# ---------------------------------------------------------------------------
# GeminiProvider
# ---------------------------------------------------------------------------

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com"
GEMINI_MODEL = "gemini-1.5-flash"
# Pattern for matching the generate-content endpoint (URL contains model name + action)
GEMINI_URL_PATTERN = f"{GEMINI_BASE_URL}/v1beta/models/{GEMINI_MODEL}:generateContent"

_GEMINI_SUCCESS_BODY = {
    "candidates": [{"content": {"parts": [{"text": "yo"}]}}]
}


class TestGeminiProviderGenerate:
    @respx.mock
    async def test_returns_text_from_response(self) -> None:
        respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="gemini-key", model=GEMINI_MODEL, client=client
            )
            result = await provider.generate("Say yo")
        assert result == "yo"

    @respx.mock
    async def test_api_key_passed_as_query_param(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="my-gemini-secret", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping")
        url_str = str(route.calls[0].request.url)
        assert "key=my-gemini-secret" in url_str

    @respx.mock
    async def test_request_json_contains_user_content(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("Tell me a joke")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["contents"] == [{"parts": [{"text": "Tell me a joke"}]}]

    @respx.mock
    async def test_request_json_contains_temperature_in_generation_config(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping", temperature=0.3)
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["generationConfig"]["temperature"] == pytest.approx(0.3)

    @respx.mock
    async def test_max_tokens_maps_to_max_output_tokens(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping", max_tokens=256)
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["generationConfig"]["maxOutputTokens"] == 256

    @respx.mock
    async def test_system_instruction_included_when_provided(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping", system="Answer in Polish.")
        import json
        body = json.loads(route.calls[0].request.content)
        assert body.get("systemInstruction") is not None

    @respx.mock
    async def test_system_instruction_omitted_when_not_provided(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping")
        import json
        body = json.loads(route.calls[0].request.content)
        assert "systemInstruction" not in body

    @respx.mock
    async def test_posts_to_correct_model_url(self) -> None:
        route = respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            await provider.generate("ping")
        assert route.called

    @respx.mock
    async def test_raises_provider_error_on_non_200(self) -> None:
        respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(400, json={"error": {"message": "bad request"}})
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            with pytest.raises(ProviderError):
                await provider.generate("ping")

    @respx.mock
    async def test_raises_provider_error_on_500(self) -> None:
        respx.post(url__startswith=GEMINI_URL_PATTERN).mock(
            return_value=httpx.Response(500, json={"error": {"message": "server error"}})
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key", model=GEMINI_MODEL, client=client
            )
            with pytest.raises(ProviderError):
                await provider.generate("ping")

    @respx.mock
    async def test_custom_base_url_is_used(self) -> None:
        custom_base = "https://gemini.proxy.example.com"
        custom_url = f"{custom_base}/v1beta/models/{GEMINI_MODEL}:generateContent"
        route = respx.post(url__startswith=custom_url).mock(
            return_value=httpx.Response(200, json=_GEMINI_SUCCESS_BODY)
        )
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(
                api_key="key",
                model=GEMINI_MODEL,
                base_url=custom_base,
                client=client,
            )
            result = await provider.generate("ping")
        assert result == "yo"
        assert route.called
