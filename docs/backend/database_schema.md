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
