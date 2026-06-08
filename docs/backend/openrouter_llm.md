# OpenRouter LLM

The backend uses OpenRouter as the real LLM provider through LangChain's
`ChatOpenRouter` integration. OpenRouter exposes an OpenAI-compatible chat
completions endpoint:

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
OPENROUTER_MODEL=openai/gpt-oss-120b:nitro
OPENROUTER_APP_URL=
OPENROUTER_APP_TITLE=TwinMind
```

`OPENROUTER_APP_URL` and `OPENROUTER_APP_TITLE` are optional OpenRouter app
attribution fields. `OPENROUTER_MODEL` defaults to
`openai/gpt-oss-120b:nitro`.

## Service

`backend.llm.openrouter.OpenRouterLLMService` accepts chat messages, converts
them to LangChain message objects, calls `ChatOpenRouter.ainvoke()`, and returns
the assistant message content, resolved model name, and usage metadata when
OpenRouter includes it.

The integration package is `langchain-openrouter`.

For JSON responses, use `complete_structured()`. It calls LangChain's
`with_structured_output(..., method="json_schema")` with a Pydantic schema and
returns a validated model instead of raw assistant text.

The service does not call OpenRouter without `OPENROUTER_API_KEY`.
