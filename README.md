# TwinMind Memory Wiki

TwinMind Memory Wiki is a FastAPI backend that ingests conversation transcripts,
extracts durable memories with an LLM, stores human-readable Markdown memory
files in S3-compatible object storage, and keeps searchable metadata in
PostgreSQL. Background memory generation runs through Celery so transcript
submission stays fast and clients can poll job status.

## Architecture

```mermaid
flowchart TD
    Client[Client or scripts/submit_transcript.py]
    API[FastAPI API]
    DB[(PostgreSQL)]
    Redis[(Redis)]
    Worker[Celery Worker]
    LLM[OpenRouter LLM]
    S3[(MinIO / S3)]

    Client -->|"POST /transcripts"| API
    API -->|"store transcript and job"| DB
    API -->|"enqueue job"| Redis
    Client -->|"GET /transcripts/jobs/job_id"| API
    API -->|"read job status"| DB
    Redis -->|"deliver job"| Worker
    Worker -->|"load transcript and update job"| DB
    Worker -->|"extract and merge memories"| LLM
    Worker -->|"upload Markdown memory files"| S3
    Worker -->|"upsert searchable memory rows"| DB
```

## Requirements

- Python 3.13+
- `uv`
- Docker and Docker Compose
- OpenRouter API key for real LLM runs

The project can run with `USE_FAKE_LLM=true` for local wiring tests, but real
memory extraction needs OpenRouter.

## Setup

Create your local environment file:

```bash
cp .env.example .env
```

Edit `.env` as needed. For real LLM calls, set:

```env
USE_FAKE_LLM=false
OPENROUTER_API_KEY=your-key
```

Install dependencies:

```bash
uv sync
```

Start local infrastructure:

```bash
make infra
```

This starts PostgreSQL, Redis, MinIO, and creates the configured MinIO bucket.
The MinIO console is available at `http://127.0.0.1:9001`.

Run database migrations:

```bash
make migrate
```

Start the API and Celery worker together:

```bash
make dev
```

The API runs at `http://127.0.0.1:8000`; FastAPI docs are available at
`http://127.0.0.1:8000/docs`.

## Try It

Submit the default multiline transcript and wait for memory generation:

```bash
uv run python scripts/submit_transcript.py
```

Submit your own transcript:

```bash
uv run python scripts/submit_transcript.py \
  --transcript "User: I prefer morning flights and Thai food."
```

Submit a transcript from a file:

```bash
uv run python scripts/submit_transcript.py --transcript-file transcript.txt
```

The script prints the transcript ingestion response and polls:

```txt
GET /transcripts/jobs/{job_id}
```

until the job reaches `completed` or `failed`.

## Useful Commands

```bash
make infra      # start postgres, redis, minio, and bucket init
make migrate    # run Alembic migrations
make api        # run only FastAPI
make worker     # run only Celery worker
make dev        # run FastAPI and worker together
make test       # run backend unit tests
```

## API Summary

- `GET /health`
- `POST /transcripts`
- `GET /transcripts/jobs/{job_id}`
- `/api/...` prefixed versions of the same routes

## Documentation

More backend notes live in [docs/README.md](docs/README.md), including database
schema, object storage, Celery, OpenRouter, prompts, transcript ingestion, and
job status details.
