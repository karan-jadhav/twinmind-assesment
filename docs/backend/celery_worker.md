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
3. Extract memory candidates using FakeLLM locally or OpenRouter when enabled.
4. Render Markdown memory files.
5. Upload Markdown to S3-compatible object storage.
6. Upsert the matching memory_files row with object metadata and content_text.
7. Mark the job completed, or failed with a sanitized error message.
```

The task returns:

```json
{
  "job_id": "job_...",
  "status": "completed",
  "memory_file_count": 1
}
```
