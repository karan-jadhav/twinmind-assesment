# Celery Worker

Celery is configured for background processing with Redis as the broker and
Redis as the result backend.

## Configuration

The Celery app lives at:

```txt
backend.worker.celery_app:celery_app
```

Settings:

```txt
REDIS_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND_URL=redis://localhost:6379/1
```

`REDIS_URL` is used as the Celery broker. `CELERY_RESULT_BACKEND_URL` is kept in
a separate Redis database so task result metadata does not share the broker DB.

## Local Worker

Start Redis first:

```bash
docker compose up redis
```

Run a worker:

```bash
uv run celery -A backend.worker.celery_app:celery_app worker --loglevel=info
```

To run FastAPI and the Celery worker together during local development:

```bash
make dev
```

`make dev` uses `Procfile.dev` through Honcho so both processes get prefixed
logs and shut down together.

## Current Tasks

`backend.worker.ping` is a lightweight smoke-test task.

`backend.worker.generate_memories` accepts a processing job ID and runs the
memory generation workflow:

```txt
1. Load processing job and transcript from PostgreSQL.
2. Mark the job as processing and increment attempts.
3. Extract memory candidates and initial Markdown using FakeLLM locally or
   OpenRouter when enabled.
4. Retrieve relevant existing memory files from PostgreSQL.
5. If there are no relevant files and candidate paths are unique, write initial
   Markdown directly.
6. Otherwise ask the LLM for a batched create/update/delete/skip memory plan.
7. Upload changed Markdown files to S3-compatible object storage.
8. Delete obsolete object storage files when the plan consolidates memories.
9. Commit memory file metadata/content_text updates to PostgreSQL.
10. Mark the job completed, or failed with a sanitized error message.
```

The service logs INFO-level timing for each major phase:

```txt
memory_generation.extraction.completed
memory_generation.retrieval.completed
memory_generation.planning.skipped
memory_generation.planning.completed
memory_generation.object.uploaded
memory_generation.db.committed
memory_generation.operation.completed
memory_generation.job.completed
```

These logs intentionally include IDs, paths, counts, and durations only. They do
not include transcript content or generated memory Markdown.

The task returns:

```json
{
  "job_id": "job_...",
  "status": "completed",
  "memory_file_count": 1
}
```
