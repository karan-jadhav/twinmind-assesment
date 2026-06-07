from collections.abc import Sequence
from typing import Any

import httpx

from backend.config import Settings, get_settings
from backend.llm.base import ChatMessage, LLMCompletion


class OpenRouterLLMService:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.http_client = http_client

    async def complete(
        self,
        *,
        messages: Sequence[ChatMessage],
        temperature: float | None = None,
        max_completion_tokens: int | None = None,
    ) -> LLMCompletion:
        if not self.settings.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY is required")

        payload: dict[str, Any] = {
            "model": self.settings.openrouter_model,
            "messages": list(messages),
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_completion_tokens is not None:
            payload["max_completion_tokens"] = max_completion_tokens

        if self.http_client is not None:
            data = await self._post_completion(self.http_client, payload)
        else:
            async with httpx.AsyncClient(
                base_url=self.settings.openrouter_base_url,
                timeout=60,
            ) as client:
                data = await self._post_completion(client, payload)

        return self._parse_completion(data)

    async def _post_completion(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        response = await client.post(
            "/chat/completions",
            headers=self._headers(),
            json=payload,
        )
        response.raise_for_status()
        return response.json()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "Content-Type": "application/json",
        }
        if self.settings.openrouter_site_url:
            headers["HTTP-Referer"] = self.settings.openrouter_site_url
        if self.settings.openrouter_app_title:
            headers["X-OpenRouter-Title"] = self.settings.openrouter_app_title
        return headers

    def _parse_completion(self, data: dict[str, Any]) -> LLMCompletion:
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenRouter response did not include choices")

        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise ValueError("OpenRouter response did not include message content")

        return LLMCompletion(
            content=content,
            model=data.get("model", self.settings.openrouter_model),
            usage=data.get("usage"),
        )

