# Database Schema

## Transcripts

`transcripts` stores the raw transcript submitted to the API. It is the first
source record for memory generation.

Columns:

```txt
id
content
metadata_json
idempotency_key
content_hash
created_at
updated_at
```

Constraints:

- Primary key on `id`.
- Unique `idempotency_key` for explicit or generated idempotency.
- Unique `content_hash` to avoid duplicate transcript processing.

The table is defined by `backend.db.models.Transcript` and included in Alembic
metadata through `alembic/env.py`.

## Processing Jobs

`processing_jobs` tracks async memory generation for each transcript.

Columns:

```txt
id
transcript_id
status
attempts
max_attempts
error_message
created_at
started_at
completed_at
updated_at
```

Constraints:

- Primary key on `id`.
- Foreign key from `transcript_id` to `transcripts.id`.
- `status` must be `queued`, `processing`, `completed`, or `failed`.
- `attempts` must be non-negative.
- `max_attempts` must be positive.

## Memory Files

`memory_files` stores one row per generated Markdown memory file. Object storage
is still the source of truth for file bytes; this table combines object metadata
with the full text needed for search.

```txt
id
path
object_key
etag
size_bytes
schema_version
content_text
line_count
source_transcript_ids
created_at
updated_at
```

Constraints and indexes:

- Primary key on `id`.
- Unique `path`.
- Unique `object_key`.
- `size_bytes` and `line_count` must be non-negative.
- GIN trigram index on `content_text` using `pg_trgm`.

`content_text` stores the full Markdown file text for grep. Line numbers and
context snippets are computed in application code, not stored as one row per
line.
