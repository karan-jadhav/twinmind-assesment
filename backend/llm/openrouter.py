from collections.abc import Sequence
from typing import TypeVar

from langchain_core.messages import AIMessage
from langchain_openrouter import ChatOpenRouter
from pydantic import BaseModel, SecretStr

from backend.config import Settings, get_settings
from backend.llm.base import ChatMessage, LLMCompletion


StructuredOutput = TypeVar("StructuredOutput", bound=BaseModel)


class OpenRouterLLMService:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        chat_model: ChatOpenRouter | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.chat_model = chat_model

    async def complete(
        self,
        *,
        messages: Sequence[ChatMessage],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> LLMCompletion:
        if not self.settings.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY is required")

        chat_model = self.chat_model or self._create_chat_model(
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
        )
        response = await chat_model.ainvoke(
            [(message["role"], message["content"]) for message in messages]
        )

        return self._parse_completion(response)

    async def complete_structured(
        self,
        *,
        messages: Sequence[ChatMessage],
        schema: type[StructuredOutput],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> StructuredOutput:
        if not self.settings.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY is required")

        chat_model = self.chat_model or self._create_chat_model(
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
        )
        structured_model = chat_model.with_structured_output(
            schema,
            method="json_schema",
        )
        response = await structured_model.ainvoke(
            [(message["role"], message["content"]) for message in messages]
        )

        if isinstance(response, schema):
            return response

        return schema.model_validate(response)

    def _create_chat_model(
        self,
        *,
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> ChatOpenRouter:
        return ChatOpenRouter(
            model=self.settings.openrouter_model,
            api_key=SecretStr(self.settings.openrouter_api_key),
            base_url=self.settings.openrouter_base_url,
            app_url=self.settings.openrouter_app_url,
            app_title=self.settings.openrouter_app_title,
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
        )

    def _parse_completion(self, message: AIMessage) -> LLMCompletion:
        content = message.content
        if not isinstance(content, str):
            content = str(message.text)

        return LLMCompletion(
            content=content,
            model=message.response_metadata.get(
                "model_name",
                self.settings.openrouter_model,
            ),
            usage=self._parse_usage(message),
        )

    def _parse_usage(self, message: AIMessage) -> dict[str, int] | None:
        if not message.usage_metadata:
            return None

        return {
            key: value
            for key, value in dict(message.usage_metadata).items()
            if isinstance(value, int)
        }
