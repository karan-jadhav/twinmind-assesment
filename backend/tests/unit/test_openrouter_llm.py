import pytest
from langchain_core.messages import AIMessage
from pydantic import BaseModel, SecretStr

from backend.config import Settings
import backend.llm.openrouter as openrouter_module
from backend.llm.openrouter import OpenRouterLLMService


def test_openrouter_settings_defaults():
    settings = Settings()

    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert settings.openrouter_model == "openai/gpt-oss-120b:nitro"
    assert settings.openrouter_app_title == "TwinMind"


def test_openrouter_service_builds_langchain_model(monkeypatch):
    captured_kwargs = {}

    class FakeChatOpenRouter:
        def __init__(self, **kwargs):
            captured_kwargs.update(kwargs)

    monkeypatch.setattr(openrouter_module, "ChatOpenRouter", FakeChatOpenRouter)
    service = OpenRouterLLMService(
        settings=Settings(
            openrouter_api_key="sk-or-test",
            openrouter_app_url="https://example.com",
            openrouter_app_title="TwinMind Test",
        )
    )

    service._create_chat_model(temperature=0.2, max_completion_tokens=128)

    assert captured_kwargs == {
        "model": "openai/gpt-oss-120b:nitro",
        "api_key": SecretStr("sk-or-test"),
        "base_url": "https://openrouter.ai/api/v1",
        "app_url": "https://example.com",
        "app_title": "TwinMind Test",
        "temperature": 0.2,
        "max_completion_tokens": 128,
    }


@pytest.mark.anyio
async def test_openrouter_service_invokes_langchain_model():
    class FakeChatModel:
        def __init__(self):
            self.messages = None

        async def ainvoke(self, messages):
            self.messages = messages
            return AIMessage(
                content="Remembered.",
                response_metadata={"model_name": "openai/gpt-oss-120b:nitro"},
                usage_metadata={
                    "input_tokens": 3,
                    "output_tokens": 2,
                    "total_tokens": 5,
                },
            )

    chat_model = FakeChatModel()
    service = OpenRouterLLMService(
        settings=Settings(openrouter_api_key="sk-or-test"),
        chat_model=chat_model,
    )

    response = await service.complete(
        messages=[
            {"role": "system", "content": "Extract memory."},
            {"role": "user", "content": "User prefers backend roles."},
        ],
    )

    assert chat_model.messages == [
        ("system", "Extract memory."),
        ("user", "User prefers backend roles."),
    ]
    assert response.content == "Remembered."
    assert response.model == "openai/gpt-oss-120b:nitro"
    assert response.usage == {
        "input_tokens": 3,
        "output_tokens": 2,
        "total_tokens": 5,
    }


@pytest.mark.anyio
async def test_openrouter_service_invokes_structured_output():
    class MemoryCandidate(BaseModel):
        title: str
        summary: str

    class FakeStructuredModel:
        def __init__(self):
            self.messages = None

        async def ainvoke(self, messages):
            self.messages = messages
            return MemoryCandidate(
                title="Remote backend preference",
                summary="The user prefers remote backend roles.",
            )

    class FakeChatModel:
        def __init__(self):
            self.schema = None
            self.method = None
            self.structured_model = FakeStructuredModel()

        def with_structured_output(self, schema, *, method):
            self.schema = schema
            self.method = method
            return self.structured_model

    chat_model = FakeChatModel()
    service = OpenRouterLLMService(
        settings=Settings(openrouter_api_key="sk-or-test"),
        chat_model=chat_model,
    )

    response = await service.complete_structured(
        messages=[
            {"role": "system", "content": "Extract memory as JSON."},
            {"role": "user", "content": "User prefers remote backend roles."},
        ],
        schema=MemoryCandidate,
    )

    assert chat_model.schema is MemoryCandidate
    assert chat_model.method == "json_schema"
    assert chat_model.structured_model.messages == [
        ("system", "Extract memory as JSON."),
        ("user", "User prefers remote backend roles."),
    ]
    assert response == MemoryCandidate(
        title="Remote backend preference",
        summary="The user prefers remote backend roles.",
    )


@pytest.mark.anyio
async def test_openrouter_service_requires_api_key():
    service = OpenRouterLLMService(settings=Settings(openrouter_api_key=""))

    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        await service.complete(messages=[{"role": "user", "content": "Hello"}])
