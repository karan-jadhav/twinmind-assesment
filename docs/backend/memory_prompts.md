# Memory Prompts

Memory extraction prompts live in `prompts/`.

## Extractor

`prompts/memory_extractor.md` converts one stored transcript into strict JSON
memory candidates. It does not produce Markdown files directly. The worker
validates the JSON, resolves paths, renders Markdown memory files, writes them
to object storage, and stores the searchable file text on `memory_files`.

The worker should call the LLM through `OpenRouterLLMService.complete_structured`
with a Pydantic schema for the expected memory candidate payload. This lets
LangChain request structured JSON from OpenRouter and validate the returned
shape before the worker processes it.

The extractor expects:

```json
{
  "transcript_id": "tr_...",
  "current_timestamp": "2026-06-07T10:00:00Z",
  "transcript": "..."
}
```

The output is:

```json
{
  "memories": []
}
```

or a list of evidence-backed memory candidates with `type`, `title`, `summary`,
`evidence`, `confidence`, `stability`, `suggested_path`, `tags`, and
`merge_intent`.

The prompt follows the no-auth assessment scope and does not include `user_id`.
