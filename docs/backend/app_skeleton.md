# FastAPI App Skeleton

The backend starts from `backend.main:create_app`, which constructs the FastAPI
application and mounts route modules.

## Layers

- `backend/api`: HTTP route modules and FastAPI dependency wiring.
- `backend/services`: application workflows and business decisions.
- `backend/repositories`: database access behind small repository classes.
- `backend/db`: SQLAlchemy base metadata, engine, session factory, and DB
  session dependency.
- `backend/schemas`: Pydantic request and response models.

## Database Dependency

Routes receive database access through `get_db_session`. The dependency yields a
SQLAlchemy `Session` from the configured session factory and closes it after the
request.

The database URL comes from `backend.config.Settings.database_url`. Plain
`postgresql://` URLs are normalized to `postgresql+psycopg://` before creating
the SQLAlchemy engine.

## Health Route

`GET /health` and `GET /api/health` both execute a lightweight `SELECT 1`
through the repository/service path. A healthy database returns:

```json
{
  "status": "ok",
  "checks": {
    "database": "ok"
  }
}
```

Future route groups should follow the same structure: route module, service,
repository, and schemas as needed.

## Transcript Route

`POST /transcripts`, `POST /api/transcripts`,
`GET /transcripts/jobs/{job_id}`, and
`GET /api/transcripts/jobs/{job_id}` use the same layering:

- `backend/api/routes_transcripts.py`
- `backend/services/transcripts.py`
- `backend/repositories/transcripts.py`
- `backend/schemas/transcripts.py`

The route stores transcripts, creates a queued processing job, and dispatches the
Celery memory-generation worker. The job status route is read-only and returns
HTTP `404` when the job ID is unknown.

Route handlers are async. CPU-bound or potentially expensive synchronous work
inside a request should be offloaded explicitly; transcript ingestion currently
does this for SHA-256 content hashing.

## Worker

Background work is configured through Celery in `backend/worker`. The Celery app
uses Redis as the broker and result backend. The worker processes queued
transcript jobs and writes generated memory files to object storage.

## LLM

Real LLM calls are isolated in `backend/llm`. The OpenRouter client uses the
OpenAI-compatible chat completions API and defaults to
`openai/gpt-oss-120b:nitro`.
