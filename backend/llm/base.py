from typing import Literal, NotRequired, TypedDict

from pydantic import BaseModel


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatCompletionOptions(TypedDict):
    temperature: NotRequired[float]
    max_completion_tokens: NotRequired[int]


class LLMCompletion(BaseModel):
    content: str
    model: str
    usage: dict[str, int] | None = None

