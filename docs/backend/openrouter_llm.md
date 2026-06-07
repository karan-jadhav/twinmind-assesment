# OpenRouter LLM

The backend uses OpenRouter as the real LLM provider. OpenRouter exposes an
OpenAI-compatible chat completions endpoint:

```txt
POST https://openrouter.ai/api/v1/chat/completions
```

Requests use `Authorization: Bearer <OPENROUTER_API_KEY>` and send a `model`
plus OpenAI-style `messages`.

## Configuration

```txt
USE_FAKE_LLM=true
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=openai/gpt-oss-120b:free
OPENROUTER_SITE_URL=
OPENROUTER_APP_TITLE=TwinMind
```

`OPENROUTER_SITE_URL` and `OPENROUTER_APP_TITLE` are optional attribution
headers. `OPENROUTER_MODEL` defaults to `openai/gpt-oss-120b:free`.

## Service

`backend.llm.openrouter.OpenRouterLLMService` accepts chat messages and returns
the first assistant message content, the resolved model name, and usage metadata
when OpenRouter includes it.

The service does not call OpenRouter without `OPENROUTER_API_KEY`.

