# Memory Prompts

Memory extraction prompts live in `prompts/`.

## Extractor

`prompts/memory_extractor.md` converts one stored transcript into strict JSON
memory candidates. Each writable candidate also includes `initial_markdown`, a
complete Markdown file body that can be written directly when there is no
relevant existing memory file. The worker validates the JSON, retrieves relevant
existing memory files, and either writes the initial Markdown directly or asks
the merger prompt for batched create/update/delete/skip operations.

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
`evidence`, `confidence`, `stability`, `suggested_path`, `initial_markdown`,
`tags`, and `merge_intent`.

`suggested_path` should use the memory tree, not a catch-all file. The prompt
routes examples like work preferences to `/preferences/work/{topic}.md`, tool
preferences to `/preferences/tools/{topic}.md`, project memories to
`/projects/{project-slug}/{topic}.md`, people memories to
`/people/{person-slug}/{topic}.md`, and dated commitments/events under
`/commitments/YYYY/MM/` or `/events/YYYY/MM/`.

The prompt follows the no-auth assessment scope and does not include `user_id`.

## Merger

`prompts/memory_merger.md` plans and applies memory changes in one batched LLM
call after the worker retrieves relevant existing memory files from Postgres.
The worker skips this call when all candidates point to unique paths and no
relevant existing memory files are found.
The worker passes:

```json
{
  "transcript_id": "tr_...",
  "current_timestamp": "2026-06-07T10:00:00Z",
  "new_memories": [],
  "existing_memory_files": [
    {
      "path": "/preferences/work/remote-backend.md",
      "content_text": "..."
    }
  ]
}
```

The merger returns batched operations:

```json
{
  "operations": [
    {
      "action": "update",
      "path": "/preferences/work/remote-backend.md",
      "markdown": "...",
      "reason": "Merged into an existing topical file.",
      "change_summary": [],
      "source_memory_indexes": [0]
    },
    {
      "action": "delete",
      "path": "/preferences/food/banana.md",
      "markdown": "",
      "reason": "Consolidated into /preferences/food/fruit.md.",
      "change_summary": [],
      "source_memory_indexes": [1]
    }
  ]
}
```

This keeps the optimized worker path to one or two LLM calls per transcript:

```txt
New paths:
1. Extract memory candidates with initial Markdown.
2. Write initial Markdown directly.

Existing or ambiguous paths:
1. Extract memory candidates with initial Markdown.
2. Retrieve relevant existing files.
3. Plan create/update/delete/skip operations and return complete Markdown files.
```

Postgres `pg_trgm` retrieval between those calls provides relevant existing
memory files without another LLM call. The merger is responsible for logical
CRUD inside returned Markdown files: create new sections, update/refine existing
sections, supersede outdated details without silently erasing useful history,
remove duplicate or low-value content, and delete obsolete narrow files after
their useful content is consolidated into a canonical topic file.
