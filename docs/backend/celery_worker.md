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

## Current Tasks

`backend.worker.ping` is a lightweight smoke-test task. Memory processing tasks
will be added after the `processing_jobs` table exists.

