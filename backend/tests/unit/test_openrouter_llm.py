import json

import httpx
import pytest

from backend.config import Settings
from backend.llm.openrouter import OpenRouterLLMService


def test_openrouter_settings_defaults():
    settings = Settings()

    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert settings.openrouter_model == "openai/gpt-oss-120b:free"


@pytest.mark.anyio
async def test_openrouter_service_sends_chat_completion_request():
    captured_request: httpx.Request | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        return httpx.Response(
            200,
            json={
                "id": "gen_123",
                "model": "openai/gpt-oss-120b:free",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Remembered.",
                        }
                    }
                ],
                "usage": {
                    "prompt_tokens": 3,
                    "completion_tokens": 2,
                    "total_tokens": 5,
                },
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://openrouter.ai/api/v1",
    ) as client:
        service = OpenRouterLLMService(
            settings=Settings(
                openrouter_api_key="sk-or-test",
                openrouter_site_url="https://example.com",
                openrouter_app_title="TwinMind Test",
            ),
            http_client=client,
        )

        response = await service.complete(
            messages=[
                {"role": "system", "content": "Extract memory."},
                {"role": "user", "content": "User prefers backend roles."},
            ],
            temperature=0.2,
            max_completion_tokens=128,
        )

    assert captured_request is not None
    assert captured_request.method == "POST"
    assert captured_request.url.path == "/api/v1/chat/completions"
    assert captured_request.headers["authorization"] == "Bearer sk-or-test"
    assert captured_request.headers["http-referer"] == "https://example.com"
    assert captured_request.headers["x-openrouter-title"] == "TwinMind Test"

    payload = json.loads(captured_request.content)
    assert payload == {
        "model": "openai/gpt-oss-120b:free",
        "messages": [
            {"role": "system", "content": "Extract memory."},
            {"role": "user", "content": "User prefers backend roles."},
        ],
        "temperature": 0.2,
        "max_completion_tokens": 128,
    }
    assert response.content == "Remembered."
    assert response.model == "openai/gpt-oss-120b:free"
    assert response.usage == {
        "prompt_tokens": 3,
        "completion_tokens": 2,
        "total_tokens": 5,
    }


@pytest.mark.anyio
async def test_openrouter_service_requires_api_key():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        base_url="https://openrouter.ai/api/v1",
    ) as client:
        service = OpenRouterLLMService(
            settings=Settings(openrouter_api_key=""),
            http_client=client,
        )

        with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
            await service.complete(messages=[{"role": "user", "content": "Hello"}])
